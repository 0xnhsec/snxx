# Static Deep Dive

Phase 2 of the workflow. Goal: understand the binary's logic without executing it. This is
where 60–80% of the work happens, because dynamic analysis without a static map wastes time.

This reference covers tool-agnostic strategy. For specific commands, see
`references/tools-reference.md`. For packed/protected binaries, see
`references/unpacking.md` first.

## Static Analysis Strategy

The trap: opening a binary in IDA/Ghidra, looking at the entry point, and following
instructions linearly. Modern malware has dispatchers, anti-analysis, and obfuscated call
graphs. You'll burn an hour on the runtime stub before you find anything useful.

The right approach: **outside-in**. Start with the artifacts you can identify cheaply
(strings, imports, exports, resources), let them point you at the interesting functions,
and only then disassemble those functions in detail.

### Outside-In Step Sequence

1. **Imports** — list every imported function. For each, ask "where would the malware use
   this API?" (e.g., `WriteProcessMemory` → injection routine; `RegSetValueExA` →
   persistence routine). This gives you a *map of behaviors* before you read a single
   instruction.

2. **Exports** — for DLLs especially. Export names tell you what the binary advertises.
   Even when exports are ordinals-only, the function bodies at those addresses are the
   entry points the loader expects.

3. **Strings** — filter for high-signal strings (URLs, file paths, mutex names, error
   messages, format strings, base64). For each interesting string, get the xref list. The
   xref tells you "this code touches this string" — that's usually a meaningful function.

4. **Resources** (PE) / `.rodata` (ELF) — many malware families embed encrypted config blobs
   as resources or in `.rodata`. Walk the resource directory (PE) or look for high-entropy
   `.rodata` regions (ELF). Note the resource IDs and types.

5. **Section layout** — compare virtual size vs raw size of each section. A section with
   `VirtualSize >> RawSize` is being expanded at runtime (often the unpacking target).
   A section with `RawSize > VirtualSize` is unusual and worth a second look.

6. **Entry point** — for PE, the entry point often lands in a CRT stub (`_mainCRTStartup`)
   that calls your `main`. Skip the stub: set a breakpoint at `main`, or look at the
   function pointers in the `.data` section that the stub references.

7. **Disassembly / decompilation of the key functions** identified above. This is where
   the time goes.

## Decompilation Strategy

Different decompilers have different strengths. Use the right one for the job:

- **Hex-Rays (IDA Pro)** — gold standard for x86/x64 decompilation. Best for nested logic,
  vtable reconstruction with the right plugins (`class_informer`, `findcrypt-yara`).
- **Ghidra** — open source, free, decent decompilation. Strengths: scripting (Jython/Java),
  good for batch analysis across many samples. Weaknesses: weaker type recovery than
  Hex-Rays on obfuscated code.
- **Binary Ninja** — best-in-class IL (BNIL/HLIL/MLIL/LLIL), great for programmatic
  analysis and lifters for unusual architectures. Strengths: API ergonomics, type library
  propagation.
- **r2 / rizin `pdg` / `pdd`** — retdec / r2ghidra plugin decompilation. Useful when no
  commercial tool is available, but quality below Hex-Rays/Ghidra native.

### Decompilation Anti-Patterns

- **Trusting the decompiler's variable types.** A `int` may actually be a struct pointer.
  Cross-check types against the function's usage in the call graph.
- **Trusting the decompiler's array bounds.** Decompilers often lose track of where a buffer
  ends; the original code may have been a manual pointer walk.
- **Reading decompiled C as if it were source.** Compiler-generated code has different
  patterns (lots of casts, pointer arithmetic, sign extensions). It's not the author's
  source.
- **Skipping the disassembly view.** The decompiler can hide important details (a `xor`
  that's actually a string-decrypt operation, an `if` that's actually a heap-spray size
  check). When something looks weird, switch to disassembly.

## Function Identification

### Finding `main`

For PE compiled with MSVC:

- Entry point is `_mainCRTStartup` (or `WinMainCRTStartup` for GUI apps). It calls:
  - `__security_init_cookie` (stack canary)
  - `__set_app_type`
  - Various CRT inits
  - Finally, calls `main` (or `wWinMain` for GUI)

To find `main` quickly: look at the call graph from the entry point. The function called
right before the CRT exit (`exit`/`ExitProcess`) is usually `main`. Or: the first call to
`GetCommandLineA`/`GetCommandLineW` is typically inside `main`'s prelude.

For GCC-built ELF:

- Entry point is `_start`, which calls `__libc_start_main` with `main` as the first
  argument. The address of `main` is loaded into `rdi` before the call.
- For PIE binaries, `main` is the first non-libc function in the call graph.

### Finding `DllMain`

For PE DLLs:

- Entry point is `_DllMainCRTStartup`, which calls `DllMain` with the same four arguments
  (`hinstDLL, fdwReason, lpvReserved`) — `rcx, rdx, r8, r9` on x64.
- `DllMain` is the function called right after CRT init, typically the function whose first
  instructions check `edx` (fdwReason) against 1 (DLL_PROCESS_ATTACH), 0 (DLL_PROCESS_DETACH),
  2 (DLL_THREAD_ATTACH), 3 (DLL_THREAD_DETACH).

### Finding Exports (DLLs)

```bash
# PE:
rabin2 -E sample.dll        # radare2/rizin exports
dumpbin /exports sample.dll # Visual Studio
python -c "import pefile; pe=pefile.PE('sample.dll'); [print(e.name, hex(e.address)) for e in pe.DIRECTORY_ENTRY_EXPORT.symbols]"
```

For each export, set a function at the export's RVA + image base. Exports are entry points
to whatever the DLL offers; very often they're just trampolines to internal functions.

### Finding Function Bodies by Import Xref

For each "high signal" import (see `references/triage.md` § 1.5), get the xref list:

- In IDA: `X` key on the import name
- In Ghidra: "References" panel on the import
- In r2: `axt sym.imp.VirtualAllocEx`
- In Binary Ninja: click the import in the linear view

Each xref is a call site. The function containing that call site is a candidate for
"interesting" — flag it.

Common high-value import → function mappings to look for:

| Import | The function containing this call likely does... |
|---|---|
| `VirtualAlloc` / `VirtualAllocEx` (RWX) | Allocate executable memory for unpacking / payload staging |
| `WriteProcessMemory` | Process injection (writing payload into another process) |
| `CreateRemoteThread` / `NtCreateThreadEx` | Thread hijack / injection |
| `QueueUserAPC` | Early bird injection |
| `NtMapViewOfSection` | Module replacement / injection |
| `SetWindowsHookExW` | SetWindowsHookEx injection |
| `RegSetValueExA` with `Run`/`RunOnce`/`Winlogon` target | Persistence via registry |
| `CreateService` / `ChangeServiceConfig` | Persistence via service |
| `schtasks` via `CreateProcessW` | Persistence via scheduled task |
| `InternetOpenUrlA` / `WinHttpOpenRequest` | HTTP C2 |
| `WSASend` / `send` / `connect` | Raw socket C2 |
| `DnsQuery_A` | DNS C2 (often DNS tunneling) |
| `CryptDecrypt` / `BCryptDecrypt` | Decrypt data (config, payload, C2 traffic) |

## Struct Recovery

When you find a function that walks a buffer with fixed offset patterns (`[esi+10h]`,
`[esi+18h]`, `[esi+1Ch]`), that's a struct access. Recover the struct:

1. List every offset accessed in the function.
2. Look at the type of each access (`dword`, `qword`, `byte`, `pointer`).
3. Look at adjacent function calls — what argument types do they expect?
4. Construct a struct in IDA/Ghidra with those fields. Apply it.
5. The decompiler will produce much cleaner output once the struct is named.

For example, after recovering a struct, you might see:

```c
struct C2Config {
    char     server_url[256];   // +0x000
    uint16_t server_port;       // +0x100
    uint16_t beacon_interval;   // +0x102 (seconds)
    uint16_t jitter;            // +0x104 (seconds)
    uint8_t  encryption_key[32]; // +0x106
    uint32_t campaign_id;       // +0x126
    char     user_agent[128];   // +0x12A
    // ...
};
```

This is gold for the report — name the struct after the malware family (`RedLineConfig`,
`CobaltStrikeConfig`) so future analysts recognize it.

## Vtable Reconstruction (C++ Malware)

C++ malware (and many loaders built with modern frameworks) use vtables. Recognize the
pattern:

- A pointer to a struct of function pointers
- The first field of the struct is typically 0 (RTTI) or a pointer to a type descriptor
- Calling a "method" goes through `mov rax, [rcx]` (load vtable), `call [rax+offset]`

Steps:

1. Find a class instance allocation — typically `operator new` followed by a constructor call.
2. The constructor's first action is usually `mov [rcx], offset vtable_XXXX` — store the vtable
   pointer in the object.
3. Follow the vtable address; list the function pointers in order. These are the class's
   virtual methods.
4. Use IDA's `class_informer` plugin or Ghidra's RTTI analyzer to auto-recover class names
   when RTTI is present.

## Crypto Signature Detection

Malware uses crypto for: payload decryption, config encryption, C2 traffic encryption,
license / serial validation. Identifying the crypto tells you what to look for next.

### Constants To Search For

| Crypto | Constant(s) | Hex pattern |
|---|---|---|
| AES | S-box | `63 7C 77 7B F2 6B 6F C5 30 01 67 2B FE D7 AB 76` |
| AES | Inverse S-box | `52 09 6A D5 30 36 A5 38 BF 40 A3 9E 81 F3 D7 FB` |
| AES | Rcon | `01 02 04 08 10 20 40 80 1B 36` |
| RC4 | KSA loop signature | Look for `256` (0x100) initialization loop with array swap |
| ChaCha20 | "expand 32-byte k" | `65 78 70 61 6E 64 20 33 32 2D 62 79 74 65 20 6B` |
| Salsa20 | "expand 32-byte k" | Same as ChaCha20 |
| MD5 | Init constants | `01 23 45 67 89 AB CD EF FE DC BA 98 76 54 32 10` (little-endian) |
| SHA-1 | Init constants | `01 23 45 67 89 AB CD EF FE DC BA 98 ...` (similar but different H1-H4) |
| SHA-256 | K[0..3] | `98 2F 8A 41 91 44 37 71 C7 BF 67 30 8C 0F B5 8E ...` |
| CRC32 | Polynomial 0xEDB88320 | Reversed-bit CRC, very common |

Use IDA's `findcrypt-yara` plugin or Ghidra's "Find Crypto Constants" — they automate this.

### Custom XOR Keys

Many malware families use single-byte or short XOR keys. Look for:

```asm
.text:0x004012A0  mov  al, [esi]           ; load byte
.text:0x004012A2  xor  al, 5Fh             ; XOR with single-byte key 0x5F
.text:0x004012A4  mov  [edi], al           ; store decrypted byte
.text:0x004012A6  inc  esi
.text:0x004012A7  inc  edi
.text:0x004012A8  loop 0x004012A0          ; ECX iterations
```

For multi-byte keys, look for:

```asm
.text:0x004012A0  mov  al, [esi]
.text:0x004012A2  xor  al, [ebx + eax_key_index]   ; key in a separate buffer
.text:0x004012A4  mov  [edi], al
.text:0x004012A6  inc  eax_key_index
.text:0x004012A8  and  eax_key_index, 0Fh         ; key length 16
```

Document the key and algorithm — this is reusable for config extraction.

## Anti-Analysis Detection

### Anti-Debug

Common checks to flag in static analysis:

| API | What it checks |
|---|---|
| `IsDebuggerPresent` | PEB.BeingDebugged flag |
| `CheckRemoteDebuggerPresent` | Same, via API |
| `NtQueryInformationProcess` (class 0x07 = ProcessDebugPort) | Debug port attached |
| `NtQueryInformationProcess` (class 0x1E = ProcessDebugObjectHandle) | Debug object |
| `NtSetInformationThread` (class 0x11 = ThreadHideFromDebugger) | Hide thread from debugger |
| `OutputDebugStringA` (in try/except) | SEH-based debugger detection |
| `int 3` (0xCC) placement | Self-debug via SEH |
| `int 2D` (0x2Dh) | Kernel debugger detection |
| RDTSC pair with subtraction | Timing check (less reliable on modern systems) |
| `NtQuerySystemInformation` (class 0x24 = SystemKernelDebuggerInformation) | Kernel debugger |

### Anti-VM / Anti-Sandbox

| Check | What it looks for |
|---|---|
| `CPUID` leaf 1, ECX bit 31 | Hypervisor present bit |
| `CPUID` leaf 0x40000000 | Hypervisor vendor string ("VMwareVMware", "Microsoft Hv", "KVMKVMKVM", "XenVMMXenVMM") |
| Registry: `HKLM\SYSTEM\CurrentControlSet\Services\Disk\Enum` value contains "VMware"/"VBOX" | Disk enumerate |
| MAC prefix `00:05:69` (VMware), `08:00:27` (VirtualBox), `00:15:5D` (Hyper-V) | Network adapter |
| Process enumeration for `vboxservice.exe`, `vboxtray.exe`, `vmtoolsd.exe`, `prl_cc.exe` (Parallels) | VM tools |
| File: `C:\Windows\System32\drivers\vboxmouse.sys`, `C:\Windows\System32\drivers\vboxguest.sys` | VBox drivers |
| Timing checks (waiting for human-like delays, large sleep → beep) | Sandbox with quick exit |
| Screen resolution check (< 1000x800) | Headless sandbox |
| Mouse movement check (cursor stays in same place for minutes) | No user interaction |
| File count in C:\Windows\System32 | Sparse sandbox installs |
| `GetForegroundWindow` always returns the same window | Automated runner |

### Code Obfuscation

| Pattern | Indicator |
|---|---|
| Frequent jumps in short succession (jmp chains) | Opaque predicates / control flow flattening |
| Long sequences of `mov reg, imm` followed by `mov reg, reg` | Junk code |
| Function with no meaningful xrefs (called only by an obscure dispatcher) | Virtualization (VMProtect-style) |
| Long switch statement (50+ cases) with similar structure | Dispatcher (control flow flattening) |
| Self-modifying code (writes to .text section) | Polymorphic / metamorphic |

For VMProtect, Themida, Enigma — see `references/unpacking.md` for unpacking strategy.

## Firmware RE

For IoT firmware (MIPS/ARM), the workflow differs:

### Step 1 — Filesystem Extraction

```bash
binwalk -e firmware.bin
# Extracts to _firmware.bin.extracted/
# Common output: squashfs-root/ or jffs2-root/

# If binwalk misses something, try:
unsquashfs squashfs-root.img         # if you find a squashfs image
jefferson jffs2_image                # for JFFS2
# Or use firmware-mod-kit
```

### Step 2 — Identify Architecture & Base Address

```bash
file _firmware.bin.extracted/bin/busybox
# Common outputs:
#   ELF 32-bit MSB executable, MIPS, MIPS-I version 1 (SYSV)  → MIPS big-endian
#   ELF 32-bit LSB executable, MIPS, MIPS-I version 1 (SYSV)  → MIPS little-endian
#   ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV)    → ARM little-endian
```

For MIPS without headers (kernel, raw blobs), you need the base address. Look for:

- OpenWrt kernels: typically `0x80000000`
- Generic MIPS: `0x80000000` for kernel, `0x00400000` for user-space ELF
- ARM ELF: `0x00400000` for static user, `0x400000` for some kernels
- ARM bare-metal: `0x8000` or `0x40000000` (vendor-specific)

Set the base address in Ghidra/IDA before loading.

### Step 3 — Identify Interesting Binaries

Look at the extracted filesystem:

- `/bin/`, `/sbin/` — base system binaries. Compare against known-good versions (look for
  modified busybox, modified dropbear, backdoored httpd).
- `/usr/bin/` — extra binaries. Backdoors often hide here.
- `/www/` — web admin panel. Look for command injection, hardcoded credentials.
- `/etc/passwd`, `/etc/shadow` — credential dump potential.
- `/etc/init.d/`, `/etc/rc.d/`, `/etc/inittab` — boot scripts. Persistence candidates.
- `/lib/modules/` — kernel modules. Rootkit candidates.

### Step 4 — Backdoor Detection

For each binary in `/usr/bin/` or `/sbin/`:

1. Get the upstream version (`busybox 1.21.1`, `dropbear 2014.65`, etc.).
2. Compare size against the upstream release. Significant size delta = modification.
3. Disassemble; look for:
   - Hardcoded credentials (`strcmp(password, "backdoor123")`)
   - Hidden commands triggered by specific input patterns (`if (strcmp(cmd, "magic") == 0)`)
   - Extra network listeners (`bind` on unusual port)
   - Conditional behavior based on `getenv("BACKDOOR")`

## Shellcode Analysis

For raw shellcode blobs (no headers):

### Step 1 — Identify Architecture

Use the entropy and first few bytes:

```bash
xxd shellcode.bin | head -10
# Patterns:
#   FC          cld              — x86 32-bit shellcode prefix
#   48 31 C9    xor rcx, rcx     — x86-64
#   65 48 8B    ...              — x86-64 with PEB access
#   EB XX       jmp short        — common
#   E8 00 00 00 00               — call-pop trick
#   ARM: e0 80 80 00 (add), eb 00 00 00 (cmp)
```

If unsure, try disassembling as multiple architectures:

```bash
objdump -D -b binary -m i386:x86-64 -M intel shellcode.bin
objdump -D -b binary -m i386 -M intel shellcode.bin
objdump -D -b binary -m arm -M force-thumb shellcode.bin
objdump -D -b binary -m mips -M mips:isa32r2 shellcode.bin
```

Or use radare2 with `e asm.arch=` to switch.

### Step 2 — Identify Decoder Stub

Most shellcode has a self-decoder (because the actual payload is encoded to bypass
character filters, e.g., null-free, alphanumeric). Patterns:

- XOR decoder loop (most common)
- Addition / subtraction decoder
- Alphanumeric decoder (alpha2-style, very recognizable)
- UTF-16 decoder (for unicode-sink shellcode)

The decoder is usually the first 30–200 bytes. Once decoded, the rest is "real" shellcode.

### Step 3 — Decode Manually or with Unicorn

For simple XOR:

```python
# Decode a single-byte XOR-encoded shellcode
with open('shellcode.bin', 'rb') as f:
    data = bytearray(f.read())
key = 0x5F   # found from disassembly
# Skip decoder stub (first 32 bytes in this example)
encoded = data[32:]
decoded = bytes(b ^ key for b in encoded)
with open('shellcode.decoded.bin', 'wb') as f:
    f.write(decoded)
```

For complex decoders, use `unicorn` to actually execute the decoder stub and dump the
decoded buffer:

```python
from unicorn import *
from unicorn.x86_const import *

ADDRESS = 0x1000000
mu = Uc(UC_ARCH_X86, UC_MODE_32)
mu.mem_map(ADDRESS, 2 * 1024 * 1024)
mu.mem_write(ADDRESS, open('shellcode.bin','rb').read())
mu.reg_write(UC_X86_REG_ESP, ADDRESS + 0x100000)
# Emulate for 100k instructions
mu.emu_start(ADDRESS, ADDRESS + len(open('shellcode.bin','rb').read()), count=100000)
# Dump memory to look for decoded payload
decoded = mu.mem_read(ADDRESS + 0x1000, 1024)
```

## Annotated Disassembly Convention

When producing annotated disassembly for the report, use this format:

```
.text:0x004012A0  55                push    ebp                        ; function prologue
.text:0x004012A1  8B EC             mov     ebp, esp
.text:0x004012A3  83 EC 20          sub     esp, 20h
.text:0x004012A6  8B 45 08          mov     eax, [ebp+arg_0]           ; arg_0 = config pointer
.text:0x004012A9  33 F6             xor     esi, esi
.text:0x004012AB  85 C0              test    eax, eax
.text:0x004012AD  74 1F              jz      short loc_4012CE          ; null config → bail
.text:0x004012AF  8B 10              mov     edx, [eax]               ; edx = first dword of config
.text:0x004012B1  89 55 FC           mov     [ebp+var_4], edx
; -- start decryption loop --
.text:0x004012B4  loc_4012B4:
.text:0x004012B4  8A 04 30          mov     al, [eax+esi]             ; load byte from config
.text:0x004012B7  34 5F              xor     al, 5Fh                   ; XOR with key 0x5F
.text:0x004012B9  88 04 30          mov     [eax+esi], al             ; write back decrypted
.text:0x004012BC  46                inc     esi
.text:0x004012BD  3B 75 FC           cmp     esi, [ebp+var_4]           ; check loop bound
.text:0x004012C0  72 F2              jb      short loc_4012B4          ; loop
; -- end decryption --
.text:0x004012C2  8B 00              mov     eax, [eax]               ; return decrypted first dword
.text:0x004012C4  8B E5              mov     esp, ebp
.text:0x004012C6  5D                pop     ebp
.text:0x004012C7  C3                ret
.text:0x004012CE  loc_4012CE:
.text:0x004012CE  33 C0              xor     eax, eax                  ; return 0 (error)
.text:0x004012D0  8B E5              mov     esp, ebp
.text:0x004012D2  5D                pop     ebp
.text:0x004012D3  C3                ret
```

Convention rules:

- **Address + bytes + mnemonic + operands + comment**. Keep columns aligned.
- **Comments on the right** for instruction-level notes (`; arg_0 = config pointer`).
- **Section comments on their own line** with `; -- ... --` markers for code blocks.
- **Label comments** (`loc_4012B4:`) stay on their own line.
- **Don't comment obvious instructions** (`push ebp` doesn't need a comment unless the
  function has weird prologue).

Aim for ~30% commented instructions — enough to guide the reader without drowning them.

## Static Analysis Output Format

For each sample, save `static_analysis.md` containing:

1. **High-level summary** (1 paragraph) — what this binary does.
2. **Identified functions** (table) — name, address, role, confidence.
3. **Recovered structs** — definitions with field semantics.
4. **Crypto / encoding used** — algorithms and keys.
5. **Anti-analysis observed** — list with offsets.
6. **Decoded config blob** (if recovered) — bytes + interpretation.
7. **Annotated disassembly** — for the 3–10 most important functions.
8. **Open questions for dynamic analysis** — explicit list of things you couldn't determine
   statically.

This file goes into the report's "Static Analysis" section.
