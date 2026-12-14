# 10 — Host input-layer takeover (keyboard / HID / evdev / uinput)

Scope: authorized assessment of a Linux host's input stack — reading keystrokes from
`/dev/input/event*`, synthesising keystrokes through `/dev/uinput`, and reaching a
keyboard's vendor channel through `/dev/hidraw*`. Own device or written scope; the
whole class is local, so "could an attacker with code execution as this user take the
keyboard?" is the question being answered.

## Step 1 — Permission matrix (this IS the boundary)

```bash
stat -c '%A %U:%G %n' /dev/input/event* /dev/uinput /dev/hidraw* /var/run/docker.sock
getfacl -p /dev/input/event11 /dev/uinput          # look for a user:<you>:rw- ACL
getent group input docker
id
cat /proc/bus/input/devices                        # name -> Handlers: ... eventN
```

Hardened shape on a modern systemd distro: `event*` and `uinput` are `root:input 0660`
with an **empty** `input` group, `hidraw*` is `0600 root:root`, and no `uaccess` ACL is
set unless udev tagged the node. Record this output verbatim — it is the negative
control, and without it a report can only show "root can read the keyboard", which is
true of every machine and proves nothing.

`/dev/input/by-id/` symlinks and `udevadm info -q property -n <node>` tell you which
physical device a node belongs to; `ID_INPUT_KEYBOARD=1` is what libinput keys off.

## Step 2 — Run the PoC as the unprivileged uid first

Same code, same arguments, no container. Capture `EACCES` on both the read node and
`/dev/uinput`. This is the finding "boundary intact" and it must exist before the
escalation result means anything.

## Step 3 — Find the group that grants device access

| Membership / setting | What it gives | How to prove it |
|---|---|---|
| `docker` (socket `srw-rw---- root:docker`) | host root in one command | `docker run --rm --privileged --entrypoint /bin/sh -v /dev:/dev IMG -c 'id; head -c0 /dev/input/event11'` |
| `podman` / `lxd` / `kvm` | similar or device-adjacent | same pattern with the runtime's privilege flag |
| `input` in `/etc/group` | direct evdev/uinput access | `id` shows it; no container needed |
| logind `uaccess` ACL on `event*` | direct access for the seat user | `getfacl` shows `user:<u>:rw-` |

Host file read as proof of root: `docker run --rm -v /:/host:ro --entrypoint /bin/sh IMG -c 'stat -c %A /host/etc/shadow; head -1 /host/etc/shadow | cut -c1-20'`.

**Pitfall:** without `--entrypoint`, an image that defines one swallows your command and
you see only the image's own startup logs — that reads like a broken run when it is a
broken invocation.

## Step 4 — Keylogging (read side)

`/dev/input/eventN` emits `struct input_event` (24 bytes on x86_64, native `llHHi`:
`sec, usec, type, code, value`). Keep `type == EV_KEY && value == 1`, map `code` to a
character, and treat `code` 42/29/97 as modifiers you report as `<SHIFT>`/`<CTRL>`.

**Attribution pitfall:** capture every keyboard node at once. A laptop has an internal
`AT Translated Set 2 keyboard` plus any USB keyboard, and the operator usually types on
the internal one without noticing. Per-device sections in the output are what make the
evidence defensible.

**Canary technique (the part that makes it evidence):** ask the operator, through a
blocking prompt, to type a fixed string on a *named* keyboard, then show the decoded
string per device. Do not ask for passwords and do not leave the capture running longer
than the canary window. Decoded output proves liveness and device attribution at once.

## Step 5 — Keystroke injection (write side)

```python
UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405c5503, 0x5501, 0x5502
```

Setup struct is `struct uinput_setup` = `input_id{bustype,vendor,product,version}` +
`name[80]` + `ff_effects_max` → pack `'HHHH80sI'` (92 bytes). Write events as
`'llHHi'` with `EV_KEY`, then `EV_SYN`.

**API pitfall:** on newer kernels the legacy `write(fd, uinput_setup)` path returns
`EINVAL`; use `ioctl(UI_DEV_SETUP, ...)` and fall back to the write only if the ioctl
fails.

**Timing pitfall:** the compositor does not have the device the instant `UI_DEV_CREATE`
returns. libinput/udev need seconds; create the device, poll the compositor's device
list (or `/proc/bus/input/devices`) until it appears — typically 5–15 s — and only then
emit keys. Destroying the device immediately after writing truncates or drops the
sequence (`roundtrip` arriving as `round` is this bug).

**Delivery pitfall:** injected keys go to whatever has focus. Never fire blind on a live
session — you will type into the operator's own windows. Spawn your own sink window
(`kitty --title SINK --hold sh -c 'cat > proof.txt'`), confirm it is the active window
by address, then inject.

**Two-level verification:**
1. Kernel roundtrip — after creating the device, open the node the kernel generated and
   read your own injected characters back. Proves real input events, not fd writes.
2. Application delivery — read the sink file after the sequence. Only this proves the
   primitive reaches a user-facing app.

**Fidelity pitfall:** a hand-built key map that sends shift as a separate press often
loses the modifier — `snxx_owned` arrives as `snxx-owned`. Either press shift before the
key and release after with an `EV_SYN` boundary, or state the limitation.

## Step 6 — Device / HID channel (analysis, not writes)

`/sys/class/input/.../report_descriptor` is world-readable: dump it with `xxd` and walk
the items. Vendor usage pages (`0x06 00 FF`, `0x06 01 FF`) with Feature (`b1 02`) or
Output (`91 02`) reports are the RGB/macro/config channel of gaming peripherals.

Writing that channel needs `/dev/hidraw*` (root) and an undocumented protocol; a bad
write can brick the unit. Analyse and report it as a hypothesis; only write on a
sacrificial device, and say so in the report.

## Step 7 — Verdict runner

Encode the outcome in an exit code so the operator can gate on it:

- `0` boundary intact **and** the escalation edge confirmed (the honest "one command away" result)
- `10` unprivileged read of `event*` already possible
- `11` unprivileged `/dev/uinput` open already possible
- `20` no root/device path found
- `30` injection primitive failed inside the privileged context

Evidence set: permission matrix, EACCES negative control, root `id` + device opens, host
file read, canary keylog, injection sink content. Hash them.

## General pitfalls

- **An empty sink is not a failure.** The sink may not have flushed, or the sequence may
  still be in flight. Re-read before you write "unconfirmed" into a report — a wrong
  negative is worse than a missing claim, and it is the one a reviewer will catch.
- **"ok" from a compositor/IPC dispatch is not delivery.** Validate with an observable
  side effect (workspace switch, focus change) before claiming synthetic input works.
- Synthesised devices are visible: `dmesg` shows `input: <name> as /devices/virtual/input/inputNN`
  and the compositor logs `libinput: New device`. That is the defender's detection point.

See `scripts/linux-kb-poc.py` for the working inject/sniff/raw/selftest implementation.
