#!/usr/bin/env python3
"""Linux input-stack PoC: uinput keystroke injection + evdev keylogging.

Run it where /dev/uinput and /dev/input are accessible to the caller: as root, as a
member of the `input` group, or inside a container granted the devices
(`docker run --rm --privileged -v /dev:/dev -v "$PWD":/work IMG python3 /work/<this>`).

Modes
  inject <text> [hold_s]   create a keyboard, wait for the compositor to pick it up,
                           type <text> into whatever has focus, then destroy it
  sniff <dev[,dev]> <sec> <out>
                           decode EV_KEY presses per device into <out>
  raw <dev> <sec> <out>    dump every input_event with relative timestamps
  selftest                 create a device, type, and read the events back from the
                           node the kernel created (proves kernel-level delivery)

Exit codes: 0 ok, 1 failure, 2 usage.
"""
import fcntl, os, struct, sys, time, glob, select

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_SETUP = 0x405c5503     # newer kernels: write(uinput_setup) returns EINVAL
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
EV_SYN, EV_KEY = 0, 1

CHARS = {'a': 30, 'b': 48, 'c': 46, 'd': 32, 'e': 18, 'f': 33, 'g': 34, 'h': 35,
         'i': 23, 'j': 36, 'k': 37, 'l': 38, 'm': 50, 'n': 49, 'o': 24, 'p': 25,
         'q': 16, 'r': 19, 's': 31, 't': 20, 'u': 22, 'v': 47, 'w': 17, 'x': 45,
         'y': 21, 'z': 44, '1': 2, '2': 3, '3': 4, '4': 5, '5': 6, '6': 7, '7': 8,
         '8': 9, '9': 10, '0': 11, '-': 12, '=': 13, '[': 26, ']': 27, ';': 39,
         "'": 40, '`': 41, '\\': 43, ',': 51, '.': 52, '/': 53, ' ': 57, '\n': 28}
REVERSE = {code: ch for ch, code in CHARS.items()}
NAME = 'SNXX Virtual Keyboard'


def _write(fd, etype, code, value):
    os.write(fd, struct.pack('llHHi', int(time.time()), 0, etype, code, value))


def _create(name=NAME):
    fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    for code in set(CHARS.values()):
        fcntl.ioctl(fd, UI_SET_KEYBIT, code)
    setup = struct.pack('HHHH80sI', 3, 0x1a2c, 0x9605, 0x0110, name.encode()[:79], 0)
    try:
        fcntl.ioctl(fd, UI_DEV_SETUP, setup)
    except OSError:
        os.write(fd, setup)
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def _node_for(name=NAME):
    for event in sorted(glob.glob('/dev/input/event*')):
        try:
            with open(event.replace('/dev/input/', '/sys/class/input/') + '/device/name') as f:
                if f.read().strip() == name:
                    return event
        except OSError:
            continue
    return None


def inject(text, hold=0.0, settle=8.0):
    fd = _create()
    time.sleep(settle)                     # compositor needs seconds, not milliseconds
    if hold:
        time.sleep(hold)
    node = _node_for()
    for ch in text:
        code = CHARS.get(ch.lower())
        if code is None:
            continue
        shift = 0x2a if (ch.isupper()) else None   # NOTE: shift fidelity is imperfect
        if shift:
            _write(fd, EV_KEY, shift, 1)
        _write(fd, EV_KEY, code, 1)
        _write(fd, EV_KEY, code, 0)
        if shift:
            _write(fd, EV_KEY, shift, 0)
        _write(fd, EV_SYN, 0, 0)
        time.sleep(0.02)
    time.sleep(0.5)                        # do not destroy mid-sequence
    fcntl.ioctl(fd, UI_DEV_DESTROY)
    os.close(fd)
    print(f'inject: {len(text)} chars as "{NAME}" (node={node})')
    return 0


def sniff(devices, seconds, outfile):
    fds = {}
    for dev in [d.strip() for d in devices.split(',') if d.strip()]:
        try:
            fds[dev] = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
        except OSError as exc:
            print(f'sniff: skip {dev}: {exc}')
    if not fds:
        return 1
    text = {dev: [] for dev in fds}
    end = time.time() + float(seconds)
    while time.time() < end:
        r, _, _ = select.select(list(fds.values()), [], [], 0.5)
        for fd in r:
            dev = next(k for k, v in fds.items() if v == fd)
            try:
                data = os.read(fd, 24 * 64)
            except (BlockingIOError, OSError):
                continue
            for off in range(0, len(data) - 23, 24):
                _, _, etype, code, value = struct.unpack_from('llHHi', data, off)
                if etype != EV_KEY or value != 1:
                    continue
                text[dev].append(REVERSE.get(code, {42: '<SHIFT>', 29: '<CTRL>', 97: '<CTRL>'}.get(code, '')))
    with open(outfile, 'w') as f:
        for dev, chars in text.items():
            joined = ''.join(chars)
            f.write(f'== {dev} ==\n{joined}\n')
            print(f'sniff: {dev} -> {joined!r}')
    return 0


def raw(device, seconds, outfile):
    try:
        fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
    except OSError as exc:
        print(f'raw: {exc}')
        return 1
    start, lines = time.time(), []
    while time.time() - start < float(seconds):
        r, _, _ = select.select([fd], [], [], 0.5)
        if not r:
            continue
        try:
            data = os.read(fd, 24 * 64)
        except (BlockingIOError, OSError):
            continue
        for off in range(0, len(data) - 23, 24):
            _, _, etype, code, value = struct.unpack_from('llHHi', data, off)
            lines.append(f't={time.time()-start:7.3f} type={etype:<3} code={code:<5} value={value}')
    with open(outfile, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'raw: {len(lines)} events -> {outfile}')
    return 0


def selftest(text='ok\n'):
    """Create a device, type into it, and decode the events back from the node the
    kernel generated — proves real input-subsystem delivery, not just fd writes."""
    fd = _create()
    time.sleep(1.0)
    node = _node_for()
    if not node:
        print('selftest: device node not found')
        return 1
    rfd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
    for ch in text:
        for value in (1, 0):
            _write(fd, EV_KEY, CHARS[ch], value)
            _write(fd, EV_SYN, 0, 0)
    time.sleep(0.5)
    got, end = [], time.time() + 2
    while time.time() < end:
        r, _, _ = select.select([rfd], [], [], 0.3)
        if not r:
            continue
        data = os.read(rfd, 24 * 64)
        for off in range(0, len(data) - 23, 24):
            _, _, etype, code, value = struct.unpack_from('llHHi', data, off)
            if etype == EV_KEY and value == 1 and code in REVERSE:
                got.append(REVERSE[code])
    os.close(rfd)
    fcntl.ioctl(fd, UI_DEV_DESTROY)
    os.close(fd)
    decoded = ''.join(got)
    print(f'selftest: {node} uid={os.getuid()} read back {decoded!r} (expected {text!r})')
    return 0 if decoded == text else 1


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    mode = sys.argv[1]
    if mode == 'inject':
        return inject(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.0)
    if mode == 'sniff':
        return sniff(sys.argv[2], sys.argv[3], sys.argv[4])
    if mode == 'raw':
        return raw(sys.argv[2], sys.argv[3], sys.argv[4])
    if mode == 'selftest':
        return selftest()
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
