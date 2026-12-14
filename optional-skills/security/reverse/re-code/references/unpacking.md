# Unpacking & Anti-Analysis Bypass

Reference for dealing with packed, VM-protected, or anti-analysis-laden binaries. Read this
when:

- Triage identified a packer (UPX, MPRESS, Themida, VMProtect, Enigma, ASPack, etc.).
- The entry point is in a section that's not the original `.text` (typical of packers).
- The binary's imports table is minimal (just `LoadLibrary` + `GetProcAddress`) and the
  rest is resolved dynamically.
- The decompiler produces garbage / crashes / infinite loops on a function.
- You hit anti-debug breakpoints early in execution.
- The binary uses anti-VM checks and won't run in your sandbox.

## General Strategy

The unpacking problem reduces to: **find the OEP (Original Entry Point) — the address where
the packer hands control to the real program — and dump the memory image at that point.**

For packers like UPX, this is mechanical and can be scripted. For VMProtect / Themida /
Enigma, this is a multi-hour to multi-day effort that involves understanding the
virtualization layer.

### Universal Unpacking Workflow

1. **Static triage** to identify the packer and predict the unpacking stub's structure.
2. **Set hardware breakpoints** (not software — bypasses most integrity checks) on:
   - `VirtualAlloc` (allocate the destination region)
   - `VirtualProtect` (often the W^X flip when execution transfers to unpacked code)
   - The "magic" `jmp eax` / `call eax` pattern that transfers control to OEP
3. **Single-step** through the unpacking loop. Watch the destination region grow.
4. **Catch the transfer to OEP** — typically a `jmp <rva>`, `call <rva>`, or `push <rva> /
   ret` where `<rva>` is in the original `.text` section's range.
5. **Dump** the memory region around OEP.
6. **Rebuild the IAT** with Scylla / ImpRec so the dumped file can be loaded in IDA/Ghidra
   with proper import resolution.

## Common Packers — Specific Strategies

### UPX (Universal)

The easiest. Two approaches:

**Approach 1 — Use the unpacker:**

```bash
upx -d sample.exe
# Outputs the unpacked sample, with original sections restored.
```

**Approach 2 — Manual unpacking (when sample has been modified to break upx -d):**

1. Load in x64dbg, set breakpoint on `VirtualProtect`.
2. Run. When `VirtualProtect` hits, the unpacked code is in memory.
3. Step out of `VirtualProtect`, look at the next instructions. Typically a `jmp <oep>`.
4. Set a hardware breakpoint on the destination address, run.
5. At OEP: use Scylla (Plugins → Scylla) to:
   - Select the active process
   - Set OEP to the current EIP
   - Click "IAT AutoSearch" → "Get Imports"
   - Fix any invalid entries (right-click → "Cut Thunk")
   - "Dump" the module → save as `unpacked.exe`
   - "Fix Dump" → save as `unpacked_fixed.exe`
6. The fixed dump loads cleanly in IDA/Ghidra.

### MPRESS

MPRESS is straightforward:

1. Set breakpoint on `VirtualAlloc`.
2. Run. The unpacker allocates a region with RWX permissions.
3. The unpacker copies decompressed code into this region.
4. Set a hardware execution breakpoint on the allocated region.
5. When it fires, you're at OEP.
6. Dump with Scylla.

### ASPack

Similar to MPRESS but with a different decompression algorithm.

1. Set breakpoint on `VirtualAlloc`.
2. The unpacker allocates a region, decompresses the original code into it.
3. After decompression, it calls `VirtualProtect` to mark the region executable.
4. Set breakpoint on `VirtualProtect` and wait for the second call (the one that grants
   `PAGE_EXECUTE_READWRITE`).
5. After that call, single-step until you see the `jmp` to the unpacked entry point.
6. Dump with Scylla.

### Themida / WinLicense

Themida is one of the harder commercial packers. It uses:

- Multiple VM layers (often 3+)
- Anti-debug via timing, exception-based checks
- Anti-VM via CPUID, registry, and file checks
- Encrypted IAT (resolved one entry at a time, dynamically)
- Code obfuscation via junk instructions and opaque predicates

**Workflow:**

1. Use ScyllaHide (built into x64dbg) with a Themida-specific profile:
   `Plugins → ScyllaHide → Profile → Themida → Apply`
2. Set hardware breakpoints on `VirtualAlloc`, `VirtualProtect`, and the
   `ntdll!LdrLoadDll` (catches dynamically-loaded dependencies).
3. Run. Themida's runtime will allocate memory, write the original code, then transfer
   control via a complex sequence of jumps and obfuscated calls.
4. The hardest part is distinguishing the "real OEP" from intermediate transfers. Look for:
   - Calls to `GetSystemTimeAsFileTime`, `GetCurrentProcessId`, `GetTickCount` (CRT init
     of the original program)
   - Stack canary init (`__security_init_cookie` — `mov edx, ___security_cookie; ...
     call __security_init_cookie`)
   - Import resolution via `LoadLibraryA` / `GetProcAddress` sequences that resolve
     well-known functions like `kernel32!CreateFileW`
5. When you see these, you're at OEP. Dump + Scylla IAT rebuild.
6. **Realistic expectation:** A Themida-protected binary with full features can take 4–12
   hours to unpack manually. Don't promise the user a quick turnaround.

**Tools that help:**

- **Themida-Unpacker scripts** on GitHub — for specific Themida versions.
- **TitanHide** — kernel-mode anti-anti-debug.
- **ScyllaHide** — user-mode anti-anti-debug with profiles per packer.
- **VMProtect / Themida unpackers on tuts4you.com** — community-published scripts.

### VMProtect

VMProtect virtualizes selected functions into a custom bytecode interpreter. You can't
fully "unpack" VMProtect in the sense of restoring original x86 code; you can only:

1. **Identify which functions are virtualized** — they will appear as a call to the
   VMProtect dispatcher (a large function with a big switch statement / jump table).
2. **Identify which functions are NOT virtualized** — these are normal x86 code, but
   possibly with junk instructions inserted.
3. **Devirtualize the virtualized functions** — requires understanding the VMProtect VM
   for that specific version. There are public devirtualizers (VMPDevirt, VMP3-devirtualizer)
   for older VMProtect 3.x; version 3.5+ is harder.

**Practical workflow for VMProtect-protected malware:**

1. Don't try to devirtualize everything. Pick the functions that matter most (config
   decryption, C2 parsing, persistence install) and focus there.
2. Use the non-virtualized functions to extract as much info as possible. VMProtect usually
   leaves `main` and small helper functions unvirtualized for performance.
3. For virtualized functions, use dynamic analysis: let the VMProtect VM execute, capture
   the inputs and outputs via Frida or debugger. Often you don't need to devirtualize —
   you just need to observe the function's behavior.
4. For config extraction specifically: the config blob is usually not virtualized (it's
   data, not code). The decryption routine might be, but you can replicate the decryption
   by observing the inputs and outputs.

### Enigma Protector

Enigma is similar to Themida but with a different VM. Anti-analysis is aggressive.

1. Use ScyllaHide with the Enigma profile.
2. Set breakpoints on `VirtualAlloc`, `VirtualProtect`, and (for Enigma) the
   `Enigma protector's` own load function (often visible by string references like
   "Enigma Protector").
3. The unpacker runs in a separate thread sometimes. Look for `CreateThread` calls.
4. After the unpacking thread finishes, the original code is in memory. The transfer to
   OEP is via a `jmp` or `call`.
5. Dump + Scylla.

### Custom Packers / Crypters

Many malware families use custom packers. General workflow:

1. Static triage to identify the unpacker stub structure.
2. Look for high-entropy section(s) that the unpacker reads from.
3. Look for low-entropy section(s) where the unpacker writes to (the destination).
4. Set a write watchpoint on the destination region. When the unpacker writes the final
   bytes (often a small jump at the start of the destination), that's OEP.
5. Set a hardware execution breakpoint on the destination region. When it fires, you're
   at OEP.
6. Dump + Scylla.

For malware-family-specific custom packers, search the family name + "unpacker" on
GitHub — researchers often publish unpackers for known families.

## Anti-Debug Bypass

### `IsDebuggerPresent` / `PEB.BeingDebugged`

The check reads the `BeingDebugged` byte at PEB+2. Bypass:

- **ScyllaHide** auto-patches this in the PEB.
- **Manual**: Set a breakpoint on `IsDebuggerPresent`, replace its return value with 0.
- **Patching**: Find the `IsDebuggerPresent` call site, patch the conditional jump
  (`jz`/`jnz`) to the opposite or to `jmp`.

### `NtQueryInformationProcess` with `ProcessDebugPort`

The check queries the debug port. Bypass:

- **ScyllaHide** hooks `NtQueryInformationProcess` and returns 0 for `ProcessDebugPort`
  queries.
- **Manual**: Hook the function in Frida and force the result to 0.

### `NtSetInformationThread` with `ThreadHideFromDebugger`

The sample hides its threads from the debugger. Bypass:

- **ScyllaHide** strips this flag.
- **Manual**: Hook `NtSetInformationThread` and ignore the `ThreadHideFromDebugger` class.

### Timing Checks (`rdtsc` / `GetTickCount` / `QueryPerformanceCounter`)

The sample measures time between two points; large delta indicates a debugger is slowing
execution. Bypass:

- **Hook the timing function** in Frida and return constant values.
- **Manually patch** the timing check at the call site.
- **Use TitanHide** (kernel-level) which can spoof these at the kernel.

### `int 3` (0xCC) Self-Check

The sample places an `int 3` in its own code and uses SEH to catch it. If a debugger is
attached, the debugger catches the breakpoint instead, and the sample's SEH never fires.

Bypass:

- In x64dbg, configure "Pass to program" for the specific breakpoint.
- Or: patch out the `int 3` instruction.

### TLS Callback Anti-Debug

TLS callbacks run before the entry point. Anti-debug code in TLS callbacks is harder to
catch because the debugger hasn't been told to start yet.

Bypass:

- In x64dbg: Options → Preferences → Exceptions → "Notify on TLS callbacks" or use the
  "TLS Callbacks" tab.
- Set breakpoints on TLS callbacks before running.
- In IDA: view the TLS directory (`PE Header → TLS Table → AddressOfCallBacks`) and
  navigate to the callback functions.

### Hardware Breakpoint Detection

Some malware reads DR0–DR7 to detect hardware breakpoints.

Bypass:

- Use a hypervisor-level debugger (HyperDbg) which doesn't touch DR registers.
- Or: use the `eXai` tool to redirect DR registers to memory-only.

## Anti-VM Bypass

### `CPUID` Hypervisor Bit (Leaf 1, ECX Bit 31)

Bypass:

- Patch the `CPUID` instruction in the sample to clear bit 31 of ECX.
- Use a hypervisor that doesn't set this bit (rare, but possible with custom KVM configs).

### Registry / File Checks for VM Tools

The sample checks for files like `C:\Windows\System32\drivers\vboxmouse.sys` or registry
keys like `HKLM\SYSTEM\CurrentControlSet\Services\VBoxGuest`.

Bypass:

- **Run in a VM that doesn't have these tools installed** — use a "clean" snapshot
  without VirtualBox Guest Additions or VMware Tools.
- **Rename or move** the offending files/keys (if they're needed for VM functionality,
  this may break the VM).
- **Hook `RegQueryValueEx` and `CreateFile`** in Frida to return "not found" for the
  specific paths.

### MAC Address Prefix

VM MAC prefixes are well-known (`00:05:69` VMware, `08:00:27` VirtualBox, etc.).

Bypass:

- Change the VM's MAC address to a "real" vendor prefix.
- Or: hook `GetAdaptersInfo` / `GetAdaptersAddresses` in Frida and spoof the MAC.

### Process Enumeration for VM Tools

The sample looks for processes like `vboxservice.exe`, `vmtoolsd.exe`.

Bypass:

- **Don't install VM tools** in the analysis VM (you'll lose clipboard sharing etc.,
  but that's the trade-off).
- **Hook `Process32First` / `Process32Next`** to skip the offending names.

### Sparse-VM Detection

The sample checks for low RAM (< 4GB), single CPU, small disk (< 60GB), few files in
`C:\Windows\System32`, no recent user files.

Bypass:

- Allocate enough RAM (4GB+), 2+ CPUs, 60GB+ disk to the analysis VM.
- Pre-populate the VM with "user-like" files (recent documents, browser history).
- Use a snapshot that's been "aged in" — boot it once, install some apps, use it for an
  hour, then snapshot.

### Sleep Acceleration

Many sandboxes accelerate `Sleep()` calls to skip long waits. Malware detects this by
sleeping for a long time and measuring the actual elapsed wall-clock time.

Bypass:

- Don't accelerate sleeps in your analysis VM.
- Hook `Sleep` and `SleepEx` to actually sleep (real time).
- If you must accelerate (for long sleeps), log that you did so the analyst knows.

## Anti-Sandbox Bypass

### Mouse Movement Detection

The sample checks for human-like mouse movement; if the cursor hasn't moved, it bails.

Bypass:

- **ANY.RUN** lets you interact with the sandbox via a virtual desktop.
- **AutoIt** scripts can simulate mouse movement in the analysis VM.
- Pre-configure the VM with a "fake user" running a script that periodically moves the mouse
  and clicks on random spots.

### Disk Size / File Count

Same as sparse-VM detection above.

### Network Connectivity Check

The sample tries to reach a known-good endpoint (`http://www.microsoft.com`, etc.). If it
fails, the sample assumes sandbox.

Bypass:

- INetSim / FakeNet-NG with a "fallback" rule that fakes responses to common endpoints.
- Real (but monitored) internet access for the analysis VM — let DNS resolve, let HTTP
  return 200, capture all of it.

## Anti-Frida Bypass

### Frida-gum Detection

The sample scans memory for `Frida` strings, the JS engine's signature, or frida-gum's
specific memory layout.

Bypass:

- **Use frida-gadget embedded in a re-packed binary** (load frida-gadget as a DLL before
  the sample starts).
- **Rename** the frida-server binary.
- **Compile frida with a custom config** that strips identifying strings.

### Detection via Specific Behavior

The sample detects Frida by checking the process's memory map for `frida-server`'s
injected memory regions.

Bypass:

- Use a non-Frida instrumentation: **DBI alternatives like DynamoRIO, Pin**.
- For Windows: **API Monitor** with all APIs ticked.
- For full coverage: **ETW + WPP + sysmon + procmon + Wireshark** as a non-intrusive
  monitoring stack (no in-process agent).

## Output Format for Unpacking

When you unpack a binary, produce an `unpacking_notes.md` containing:

1. **Packer identified** — name, version if known.
2. **Anti-analysis techniques observed** — list with offsets.
3. **Bypasses applied** — list (ScyllaHide profile, manual patches, etc.).
4. **OEP** — RVA + VA where you found the original entry point.
5. **Unpacked file** — hash, location.
6. **IAT rebuild** — was it successful? Missing imports?
7. **What didn't unpack** — VM-protected functions, encrypted resources, etc.
8. **Time spent** — honest estimate, useful for capacity planning.

## Realistic Time Budgets

Set expectations with the user:

| Packer | Typical unpacking time |
|---|---|
| UPX | < 5 minutes |
| MPRESS / ASPack | 30 minutes |
| Enigma | 4–8 hours |
| Themida (full features) | 4–12 hours |
| VMProtect (partial devirtualization) | 8–24 hours |
| VMProtect (full devirtualization) | days; often not feasible |
| Custom packer | 1–8 hours, varies |

If the user expects a 30-minute turnaround on a Themida-protected sample, push back. They
need to know the time cost so they can make decisions (live with partial analysis, get
more resources, escalate to a specialist).
