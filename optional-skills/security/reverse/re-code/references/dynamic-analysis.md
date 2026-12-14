# Dynamic Analysis

Phase 3 of the workflow. Goal: confirm hypotheses from Phase 2 by observing the binary's
behavior at runtime. This phase is mandatory whenever the sample:

- Uses dynamic API resolution (`LoadLibraryA` + `GetProcAddress` heavy)
- Has staged payloads (downloads stage 2 from C2 at runtime)
- Has anti-analysis that affects static interpretation
- Uses packers / crypters that hide the real code at rest
- Has configuration that's encrypted with a runtime-derived key

Static-only conclusions on these samples will be wrong more often than not.

## Lab Setup — Hard Rules

Before any dynamic work:

1. **Isolated VM.** Host-only or internal network only. NO bridged networking to the user's
   real LAN. Snapshots saved; revert after analysis.
2. **No real credentials on the analysis VM.** No real email accounts logged in, no real
   SSH keys, no real corporate certificates. Assume the sample exfiltrates everything it can
   reach.
3. **Controlled network.** Use INetSim or FakeNet-NG to absorb outbound traffic and capture
   it. If you must let the sample reach real C2, do so only via a NAT'd VM with the C2
   destination added to a blocklist as soon as you've captured what you need.
4. **Logging everything.** Sysmon with a comprehensive config (SwiftOnSecurity or
   Olaf Hartong's sysmon-modular). Process Monitor (procmon) for file + registry. Wireshark
   on the host for network. ETW for .NET assemblies. API Monitor for per-call API logging.
5. **Snapshot before, revert after.** Never reuse a "dirty" analysis VM for a new sample
   without reverting to a known-clean snapshot. Cross-contamination between samples is a
   real risk and wastes hours of confused analysis.

## Dynamic Analysis Strategy

### Strategy 1 — Sandbox Run (10–30 min)

Always start with a sandbox run. Sandboxes give you a 30,000-ft view of behavior in a
controlled environment, with detailed logging.

**Tool choices:**

- **Cuckoo / Cuckoo-modified** — self-hosted, full control over analysis VM, JSON report
  output, automated network capture.
- **ANY.RUN** — commercial interactive sandbox; you can click to interact with the sample.
  Useful for samples that wait for user behavior.
- **Joe Sandbox** — commercial, deep behavioral analysis, good YARA-on-memory feature.
- **FireEye AX** — enterprise-grade sandbox; rare outside IR teams.
- **VMRay** — commercial, hypervisor-level introspection (no in-guest agent — survives
  anti-sandbox evasion better than agent-based).

**What to capture from a sandbox run:**

- Process tree (parent/child relationships, command lines)
- File system activity (created/modified/deleted files, paths)
- Registry activity (created/modified keys, values)
- Network activity (DNS queries, connections, packets, decrypted TLS if available)
- API call sequence (sandbox-tracked)
- Memory dumps (of the sample and any injected processes)
- Captured payloads (downloaded stage 2, dropped files)

**Anti-sandbox evasion warning:** many samples check for sandbox artifacts (specific
usernames like `sandbox`, low RAM, single CPU, lack of recent user files). If a sandbox
run produces no behavior, suspect evasion and move to manual dynamic analysis below.

### Strategy 2 — Manual Debugger Run (1–4 hours)

For samples that evade sandboxes or for which sandbox output is insufficient.

**Tool choices:**

- **x64dbg** — best free Windows debugger. Plugins: Scylla (dump + IAT rebuild),
  ScyllaHide (anti-anti-debug), xAnalyzer (auto-comments).
- **WinDbg** — Microsoft's debugger, best for kernel-mode and post-mortem.
- **GDB with GEF** — Linux user-mode (use `gef` or `pwndbg` overlay).
- **GDB + QEMU** — kernel-mode / IoT firmware MIPS/ARM debugging.
- **HyperDbg** — hypervisor-level debugger, harder to detect.

**Breakpoint strategy (Windows):**

Start with these breakpoints and let the sample run. Each hit tells you something:

```
bp VirtualAlloc           ; memory allocation — often unpacking start
bp VirtualAllocEx         ; cross-process allocation — injection
bp VirtualProtect         ; often W^X flip after payload decryption
bp WriteProcessMemory     ; cross-process write — injection
bp CreateProcessW         ; child process spawn
bp CreateRemoteThread     ; classic injection
bp NtCreateThreadEx       ; modern injection
bp LoadLibraryA           ; DLL load
bp LoadLibraryExA
bp GetProcAddress          ; dynamic API resolution
bp LdrLoadDll              ; ntdll-level load (some bypass LoadLibrary hooks)
bp RegSetValueExA          ; persistence
bp InternetOpenA
bp InternetOpenUrlA
bp HttpSendRequestA
bp WinHttpOpen
bp WinHttpOpenRequest
bp WinHttpSendRequest
bp socket
bp connect
bp send
bp recv
bp WSAStartup
bp CryptDecrypt
bp BCryptDecrypt
```

For each hit: log the call stack, examine arguments, often single-step over the call and
continue.

**For unpackers specifically:**

Set breakpoints on `VirtualAlloc` and `VirtualProtect`. When you hit a `VirtualProtect`
on a memory region with `PAGE_EXECUTE_READWRITE` (0x40), that's almost certainly the
unpacked code. Dump that region and reload it into your disassembler.

Use Scylla (built into x64dbg) to rebuild the IAT of the dumped module.

### Strategy 3 — Frida API Tracing (1–3 hours)

For samples where you need argument-level detail that the debugger can't easily give you.

**Install Frida:**

```bash
pip install frida frida-tools
# For Windows host with Android/iOS device:
#   pip install frida-tools
#   Push frida-server to the device, run as root
```

**Quick-trace with `frida-trace`:**

```bash
# Trace every call to specified APIs (auto-generates JS handlers):
frida-trace -i "CreateProcessW" -i "WriteProcessMemory" -i "VirtualAllocEx" \
  -i "InternetOpen*" -i "WinHttp*" -i "RegSetValue*" -- sample.exe

# IAT-style (trace calls through specific module's exports):
frida-trace -i "*!*VirtualAllocEx" -- sample.exe
```

**Custom Frida script (save as `trace.js`):**

```javascript
// Hook WriteProcessMemory and dump arguments + a portion of the buffer
var WriteProcessMemory = Module.getExportByName('kernel32.dll', 'WriteProcessMemory');
Interceptor.attach(WriteProcessMemory, {
  onEnter: function (args) {
    this.hProcess = args[0];
    this.lpBaseAddress = args[1];
    this.lpBuffer = args[2];
    this.nSize = args[3].toInt32();
    console.log('[+] WriteProcessMemory');
    console.log('    hProcess:        ' + this.hProcess);
    console.log('    lpBaseAddress:    ' + this.lpBaseAddress);
    console.log('    nSize:            0x' + this.nSize.toString(16));
    if (this.nSize > 0 && this.nSize < 4096) {
      console.log('    buffer (first 64): ' + hexdump(this.lpBuffer, { length: Math.min(64, this.nSize) }));
    }
  },
  onLeave: function (retval) {
    console.log('    -> returned ' + retval);
  }
});

// Hook every LoadLibrary call to log the requested DLL
var LoadLibraryA = Module.getExportByName('kernel32.dll', 'LoadLibraryA');
Interceptor.attach(LoadLibraryA, {
  onEnter: function (args) {
    console.log('[+] LoadLibraryA("' + args[0].readCString() + '")');
  }
});

// Hook every GetProcAddress to log the requested function
var GetProcAddress = Module.getExportByName('kernel32.dll', 'GetProcAddress');
Interceptor.attach(GetProcAddress, {
  onEnter: function (args) {
    var fnName = args[1].readCString();
    console.log('[+] GetProcAddress("' + fnName + '")');
  }
});

// Hook InternetOpenUrl and dump the URL
var InternetOpenUrlA = Module.getExportByName('wininet.dll', 'InternetOpenUrlA');
if (InternetOpenUrlA) {
  Interceptor.attach(InternetOpenUrlA, {
    onEnter: function (args) {
      var url = args[1].readCString();
      console.log('[+] InternetOpenUrlA URL: ' + url);
    }
  });
}
```

Run with: `frida -f C:\\path\\to\\sample.exe -l trace.js` or
`frida -n sample.exe -l trace.js` (attach to running process).

**Anti-Frida evasion:** Frida injects a JS engine and modifies the process; many samples
detect this. Mitigations:

- Use `frida-gadget` embedded into a re-packed version of the sample (advanced).
- Use frida's `--runtime=qjs` (QuickJS) which is less detectable than V8.
- For hostile evasion, fall back to ETW + WPP or a custom debugger.

### Strategy 4 — Network Capture & TLS Interception

Capture all traffic with Wireshark or tcpdump on the host:

```bash
# Linux/macOS host:
sudo tcpdump -i any -w capture.pcap host <vm-ip>

# Windows host (Wireshark):
# - Select VM adapter
# - Capture filter: host <vm-ip>
# - Start capture
```

For TLS interception:

- **Schannel-based samples** (uses `wininet.dll`, `winhttp.dll`, or `schannel.dll`):
  Set the `SSLKEYLOGFILE` environment variable to a file path. Modern schannel supports
  it. Wireshark will use the keys to decrypt the captured TLS traffic.
- **WinHTTP samples**: WinHTTP does NOT honor `SSLKEYLOGFILE` historically. Use a proxy
  like mitmproxy with the sample's process configured to use it. Some samples bypass system
  proxies; patch the proxy check or use a transparent proxy.
- **Custom TLS (samples that roll their own TLS using OpenSSL/BoringSSL statically)**:
  Use Frida to hook `SSL_write` and `SSL_read` and dump plaintext. For statically-linked
  OpenSSL, find the function by crypto signatures.
- **Fully custom crypto (no TLS at all)**: capture the raw bytes, then replicate the
  algorithm in Python to decode. See `references/c2-reversing.md`.

**mitmproxy quick start:**

```bash
mitmweb -p 8080 --mode regular --set ssl_insecure=true
# On the analysis VM:
#   - Set HTTP proxy to <mitm-host>:8080
#   - Visit mitm.it to install the mitmproxy CA cert as a trusted root
# Then run the sample.
```

### Strategy 5 — IoT Firmware Emulation

For IoT firmware, you often need to actually run the binary to extract runtime behavior.
Use QEMU user-mode or full-system emulation.

**QEMU user-mode (single binary):**

```bash
# For ARM binary:
qemu-arm-static _firmware.bin.extracted/bin/busybox
# For MIPS big-endian binary:
qemu-mips-static _firmware.bin.extracted/bin/busybox
# For MIPS little-endian:
qemu-mipsel-static _firmware.bin.extracted/bin/busybox

# With library paths:
qemu-mips-static -L _firmware.bin.extracted/ ./bin/busybox
```

**Full-system emulation (Firmadyne / firmwalker):**

Firmadyne is a framework for emulating entire firmware images:

```bash
# Clone and follow setup:
# https://github.com/firmadyne/firmadyne
# Workflow:
#   1. Extract firmware with binwalk
#   2. Identify architecture
#   3. Build QEMU image
#   4. Run the firmware in QEMU
#   5. Use nmap to discover the now-live web interface
#   6. Connect to it for dynamic analysis
```

**Firmwalker** (quick scan of extracted filesystem):

```bash
# https://github.com/craigz28/firmwalker
./firmwalker.sh _firmware.bin.extracted/
# Looks for: credentials, backdoors, hidden endpoints, default config
```

For samples that won't run cleanly under QEMU (timing-sensitive, hardware-dependent, custom
kernel), fall back to Ghidra's emulator or unicorn for partial dynamic behavior.

### Strategy 6 — Shellcode Emulation

For raw shellcode blobs that you don't want to execute on a real machine, use Unicorn:

```python
from unicorn import *
from unicorn.x86_const import *

ADDRESS = 0x1000000
STACK   = ADDRESS + 0x100000

with open('shellcode.bin', 'rb') as f:
    code = f.read()

mu = Uc(UC_ARCH_X86, UC_MODE_32)
mu.mem_map(ADDRESS, 2 * 1024 * 1024)
mu.mem_write(ADDRESS, code)
# Initialize stack
mu.reg_write(UC_X86_REG_ESP, STACK + 0x8000)
mu.reg_write(UC_X86_REG_EBP, STACK + 0x8000)

# Hook every instruction (optional)
def hook_code(uc, address, size, user_data):
    print(f"  0x{address:08x}: {uc.mem_read(address, size).hex()}")

mu.hook_add(UC_HOOK_CODE, hook_code)

# Hook syscalls (Linux x86 shellcode)
def hook_syscall(uc, user_data):
    eax = uc.reg_read(UC_X86_REG_EAX)
    if eax == 1:  # exit
        uc.emu_stop()
    # ... implement other syscalls as needed

mu.hook_add(UC_HOOK_INSN, hook_syscall, None, 1, 0, UC_X86_INS_SYSCALL)

try:
    mu.emu_start(ADDRESS, ADDRESS + len(code), count=500000)
except UcError as e:
    print(f"Emulation stopped: {e}")
```

For Windows shellcode that needs API access, you'll need to set up a "Windows API shim"
in emulated memory — basically fake `kernel32`/`ntdll` exports that the shellcode resolves
via PEB walk. Tools:

- **Spearator** (or similar) — emulates Windows API for shellcode analysis.
- **Specter** — Python library for shellcode analysis with Windows API emulation.

For angr-based symbolic execution (when you need to find a specific input that triggers a
behavior):

```python
import angr
proj = angr.Project('shellcode.bin', main_opts={'backend': 'blob', 'arch': 'x86'})
state = proj.factory.entry_state()
simgr = proj.factory.simulation_manager(state)
simgr.explore(find=lambda s: b'success' in s.posix.dumps(1))
if simgr.found:
    s = simgr.found[0]
    print(f"Input: {s.posix.dumps(0)}")
    print(f"Output: {s.posix.dumps(1)}")
```

## Dynamic Analysis Output Format

For each sample, save `dynamic_analysis.md` containing:

1. **Run environment** — VM image, OS version, sandbox used, logging tools.
2. **Sandbox observations** — process tree, file/registry/network events.
3. **Debugger findings** — breakpoints hit, behavior at each hit.
4. **Frida API trace** — relevant API calls with arguments (filtered to high-signal calls).
5. **Network observations** — C2 endpoints, protocols, request patterns, decoded payloads.
6. **Memory dump analysis** — what was found in process memory after the run.
7. **Stage 2 / dropped payload analysis** — hashes, identification, separate triage card.
8. **Confirmed vs unconfirmed static hypotheses** — explicit list of what was confirmed,
   what was refuted, what remains unknown.

## Anti-Detection of Anti-Analysis

Some malware detects that you're detecting it. Patterns:

- **Hash-checked debugger detection**: malware hashes its own .text section; if it's been
  patched (breakpoint), the hash won't match. Bypass: use hardware breakpoints (dr0–dr3) or
  hypervisor-level debugging.
- **Frida-gum detection**: malware scans for `Frida` strings or the JS engine's memory
  pattern. Bypass: use frida-server with a renamed binary, or use eBPF-based tracing.
- **TLS callback checks**: TLS callbacks run before the entry point and can detect patching.
  Inspect the TLS directory.
- **Parent process check**: malware checks if its parent is `explorer.exe`. Bypass: launch
  from a non-obvious parent or use Process Hacker.

When you hit a wall on anti-analysis, see `references/unpacking.md` for bypass strategies.
