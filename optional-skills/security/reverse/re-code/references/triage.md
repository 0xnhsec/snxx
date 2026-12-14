# Triage & Identification

Phase 1 of the workflow. Goal: 5–15 minutes per sample, decide whether to invest in deeper
analysis, flag obvious family/actor, capture the metadata that will be needed later for
campaign correlation.

## The Triage Sequence

Run these in order. Stop early when you have enough signal to make a routing decision.

### 1.1 — File Type, Architecture, Endianness

For **PE (Windows)**:

```bash
file sample.exe
# Output: PE32 executable (GUI) Intel 80386, for MS Windows, 6 sections
# Output: PE32+ executable (console) x86-64, for MS Windows, 8 sections

# Deeper header dump:
objdump -x sample.exe         # if you have binutils
dumpbin /headers sample.exe   # if you have Visual Studio
rabin2 -I sample.exe          # if you have radare2/rizin installed
pefile -d sample.exe          # python -m pefile sample.exe
```

For **ELF (Linux, IoT)**:

```bash
file sample
# Output: ELF 64-bit LSB executable, x86-64, version 1 (SYSV), statically linked
# Output: ELF 32-bit MSB executable, ARM, EABI5, version 1 (SYSV), stripped

readelf -h sample
readelf -l sample   # program headers
readelf -S sample   # section headers
readelf -d sample   # dynamic section
```

For **Mach-O (macOS / iOS)**:

```bash
file sample
otool -h sample
otool -L sample
```

For **Firmware (raw blobs, U-Boot, OpenWrt images)**:

```bash
file firmware.bin
# Often: "data" — not helpful. Use binwalk:
binwalk firmware.bin
# Look for: gzip streams, LZMA kernels, squashfs, jffs2, uImage headers, CPIO
# Extract:
binwalk -e firmware.bin
# Then identify each extracted component with `file` again.
```

For **shellcode blobs** (raw position-independent code, often from a PoC or extracted stage):

```bash
file shellcode.bin
# Usually: "data" with no useful info. Get entropy + size, then:
xxd shellcode.bin | head -50      # eye-check for known patterns
entropy shellcode.bin             # or use scripts/pe_triage.py helper adapted for raw blobs
objdump -D -b binary -m i386:x86-64 -M intel shellcode.bin
# Disassemble as raw x86-64. Try multiple modes if unsure (i386 vs i386:x86-64).
```

### 1.2 — Hashes

```bash
md5sum    sample
sha1sum   sample
sha256sum sample

# Import hash (imphash) — requires pefile (PE only):
python -c "import pefile; pe=pefile.PE('sample.exe'); print(pe.get_imphash())"

# Fuzzy hashes:
ssdeep sample.exe > sample.exe.ssdeep
tlsh sample.exe > sample.exe.tlsh   # if tlsh utility available

# Check them:
# VirusTotal:    https://www.virustotal.com/gui/search/<sha256>
# MalwareBazaar: https://bazaar.abuse.ch/sample/<sha256>/
# ANY.RUN:       https://app.any.run/search?hash=<sha256>
# MalShare:      https://malshare.com/sample.php?action=search&query=<sha256>
# MISP (if user has instance access): via API
```

**Pivot ordering for finding related samples:**

1. SHA256 exact match → known sample, just pull existing report
2. ssdeep similarity (≥70%) → likely same packer/variant, deep-compare
3. imphash exact match → same importer layout, almost certainly same malware family
4. TLSH cluster at distance ≤ 30 → same author/compile batch
5. First 16 bytes of `.text` section match → same loader stub, different config

### 1.3 — Packer / Compiler Detection

For **PE**:

```bash
# Detect common packers (UPX, MPRESS, Themida, VMProtect, ASPack, PECompact, Enigma):
diec sample.exe            # Detect It Easy — best in class
peid sample.exe            # PEiD — legacy but still useful for older packers
# Or via Python:
python -c "
import pefile
pe = pefile.PE('sample.exe')
print('Sections:')
for s in pe.sections:
    name = s.Name.rstrip(b'\\x00').decode('latin-1', errors='replace')
    print(f'  {name:10s}  vsize={s.Misc_VirtualSize:#x}  rawsize={s.SizeOfRawData:#x}  ent={entropy(s):.2f}')
print(f'EP: {pe.OPTIONAL_HEADER.AddressOfEntryPoint:#x}')
print(f'Timestamp: {pe.FILE_HEADER.TimeDateStamp} ({pe.FILE_HEADER.TimeDateStamp})')
"
```

Section entropy cheat sheet (typical values for packed vs unpacked):

| Section | Normal PE | UPX | Themida | VMProtect | mpress |
|---|---|---|---|---|---|
| `.text` | 6.0–6.8 | 7.5+ | 7.0–7.8 | 7.5+ | 7.5+ |
| `.data` | 4.5–5.5 | — | 7.0+ | 6.5+ | 6.5+ |
| `.rsrc` | 4.0–5.0 | — | 5.5+ | 5.5+ | 5.5+ |
| New section | — | UPX0/UPX1 | .themida/.taggant | .vmp0/.vmp1 | .MPRESS1 |

Section names to flag: `UPX0/UPX1`, `.themida`, `.vmp0/.vmp1`, `.aspack`, `.enigma1/.enigma2`,
`.petite`, `.MPRESS1/.MPRESS2`, `pec1/pec2`, `.nsp0/.nsp1` (NsPack), `.idata/.rsrc` removed
or combined, empty `UPX0` (size 0 raw, virtual only — classic UPX indicator).

For **ELF** packed binaries — much rarer but does exist (e.g., UPX-ELF, custom crypters):

```bash
readelf -S sample
# Look for: high-entropy sections, no `.symtab`/`.strtab` (stripped), suspicious section names
# (.upx, .packed, .encrypted), entry point outside any normal section
```

For **firmware**:

```bash
binwalk -E firmware.bin   # entropy scan — high entropy regions = compressed/encrypted
# Look for plateaus: long stretches at 7.99+ = likely encrypted/compressed
```

### 1.4 — String Extraction

```bash
# Quick:
strings -n 8 sample.exe | head -200
strings -n 8 sample.exe | wc -l    # count — if very low for size, it's packed

# Encoded (UTF-16 — important for Windows API strings):
strings -e l -n 8 sample.exe       # little-endian UTF-16

# With offset (so you can xref in disassembler):
strings -t x -n 8 sample.exe

# Filter for interesting classes:
strings -n 8 sample.exe | grep -iE 'http|https|\.exe|\.dll|cmd\.exe|powershell|/tmp/|/etc/|/var/|mutex|\.dat|\.cfg|\.ini|user-agent|registry|hkey_|software\\\\'  # no-tmp: ok — IOC grep pattern, not a scratch path
strings -e l -n 8 sample.exe | grep -iE 'mutex|secretnamedpipe|hkey_current_user|\\\\software\\\\'
```

Look for and flag:

- URLs / IPs / domains — C2 candidates, secondary stage download
- Mutex / event names — family fingerprint, often unique per campaign
- File paths — staging locations, persistence targets
- Registry paths — persistence locations, configuration storage
- PDB paths — `C:\Users\<user>\source\repos\<project>\<binary>\obj\Release\<binary>.pdb` — strong
  attribution signal (build machine path, username)
- Build timestamps + compile flags via `_MSC_VER`, `__GNUC__`, `GCC:`
- Embedded PE — `MZ\x90\x00\x03\x00` header inside another binary (stage 2 dropper)
- Base64 — high proportion of `=` and base64 alphabet suggests encoded blobs; check entropy of
  decoded form
- URLs containing `?` `&` `=` — likely C2 with parameters; document the parameter naming
- User-agent strings — sometimes unique enough to be a detection signal

### 1.5 — Import Table Quick Read

```bash
# PE:
rabin2 -i sample.exe        # radare2/rizin
dumpbin /imports sample.exe # Visual Studio
python -m pefile sample.exe # show imports in Python

# ELF:
readelf -d sample           # DT_NEEDED entries
objdump -T sample           # dynamic symbols
```

What the import set tells you immediately:

| Import profile | Likely behavior |
|---|---|
| `LoadLibraryA` + `GetProcAddress` + almost nothing else | Dynamic resolution / packed / staged loader — flag for unpacking |
| `VirtualAllocEx` + `WriteProcessMemory` + `CreateRemoteThread` | Process injection |
| `CreateProcessW` + `WriteProcessMemory` + `CreateRemoteThread` (parent→child) | Process hollowing |
| `RegCreateKeyExA` + `RegSetValueExA` + `HKLM\Software\Microsoft\Windows\CurrentVersion\Run` | Persistence via Run key |
| `WSAStartup` + `socket` + `connect` + `send`/`recv` | Network/C2 capability |
| `InternetOpen` + `InternetOpenUrl` + `HttpSendRequest` | HTTP C2 |
| `CryptAcquireContext` + `CryptImportKey` + `CryptDecrypt` | Windows CryptoAPI use |
| `BCryptOpenAlgorithmProvider` + `BCryptDecrypt` | CNG (modern crypto) |
| `IsDebuggerPresent` + `CheckRemoteDebuggerPresent` + `NtQueryInformationProcess` | Anti-debug |
| `GetSystemMetrics` + `GetCursorPos` + `GetTickCount` (many calls) | Sandbox evasion via user interaction monitoring |
| Almost no imports + high entropy | Packed / shellcode / VMProtect |
| `CreateService` + `StartServiceW` | Persistence via service |

### 1.6 — Compile Timestamp & Build Artifacts

```bash
# PE compile timestamp:
python -c "
import pefile, datetime
pe = pefile.PE('sample.exe')
ts = pe.FILE_HEADER.TimeDateStamp
print(f'Timestamp: {ts}')
print(f'Compiled:  {datetime.datetime.utcfromtimestamp(ts).isoformat()}Z')
"

# PDB path (if present in debug directory):
python -c "
import pefile
pe = pefile.PE('sample.exe', fast_load=False)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DEBUG']])
for d in pe.DIRECTORY_ENTRY_DEBUG:
    if hasattr(d, 'entry') and hasattr(d.entry, 'PdbFileName'):
        print(f'PDB: {d.entry.PdbFileName.decode(\"utf-8\", errors=\"replace\")}')
"
```

Build-time forensic signals:

- **Compile timestamp cluster** — multiple samples compiled within minutes/hours of each
  other suggest same build pipeline. Plot the timestamps.
- **Office hours pattern** — timestamps cluster within 8 AM–6 PM in a specific timezone
  suggests the operator's timezone. Convert UTC timestamps to candidate timezones and look
  for a consistent "workday" pattern.
- **PDB path username** — `C:\Users\evil\source\...` → the build machine's user account name
- **PDB path drive letter** — most legitimate software builds on `C:\`. Unusual drive letters
  (`D:\`, `E:\`) can hint at a virtualized or developer-specific build environment.
- **Compiler version** — `_MSC_VER == 1930` → Visual Studio 2022, `1929` → 2019 16.11, etc.
  Unusual combinations (modern compiler + old SDK) can hint at custom toolchains.

### 1.7 — IoT/Firmware Specific Triage

```bash
# After binwalk extraction, identify architecture:
file _firmware.bin.extracted/*
# Common: MIPS big-endian (most routers), MIPS little-endian, ARM little-endian (newer devices)

# Look for:
# - /etc/passwd, /etc/shadow — embedded credentials
# - /etc/init.d/ scripts — boot-time services
# - webroot (often www/) — admin panel code (look for hardcoded creds, command injection points)
# - /bin/ /sbin/ binaries — backdoor candidates (mirai variants, etc.)
# - kernel modules — rootkit candidates
# - Configuration files (nvram, /etc/config/) — often contain secrets

# Identify the firmware's base address for static analysis:
binwalk -A firmware.bin   # architecture scan
# Often need to set base in IDA/Ghidra manually: 0x80000000 (MIPS), 0x400000 (ARM ELF), etc.
```

### 1.8 — Shellcode Specific Triage

```bash
# Raw blob — no headers. Start with entropy and entropy ratio (first vs last 1KB):
python -c "
import math, collections
with open('shellcode.bin','rb') as f: data = f.read()
def ent(b):
    c = collections.Counter(b)
    return -sum((n/len(b))*math.log2(n/len(b)) for n in c.values())
print(f'Size: {len(data)} bytes')
print(f'Overall entropy: {ent(data):.3f}')
print(f'First 256 bytes entropy: {ent(data[:256]):.3f}')
print(f'Last 256 bytes entropy: {ent(data[-256:]):.3f}')
"
```

Patterns to look for:

- `FC` (cld) as first byte — common x86 shellcode prefix (reset direction flag for stosb)
- `EB XX` (jmp short) early — often a "find the base address" jump
- `64:A1 30 00 00 00` — `mov eax, fs:[30h]` (PEB access — used for self-decoding shellcode)
- `65:48 8B 04 25 60 00 00 00` — `mov rax, gs:[60h]` (PEB on x64)
- `E8 00 00 00 00 5D` (call +0; pop rbp) — call-pop trick to get own address

### 1.9 — Known Campaign / Family Quick Match

Before you spend an hour on a sample, check whether someone else already has:

1. SHA256 on VirusTotal — read the comments and the "Behavior" tab (when available).
2. MalwareBazaar page — tags often include family name and actor.
3. ANY.RUN — search by hash, watch the playback if available.
4. Search GitHub for the first 32 hex chars of the SHA256 — researchers sometimes publish
   analysis with hash in commit messages.
5. Search for distinctive strings on Google with quotes — mutex names, custom User-Agent
   strings, unique error messages.

If you find a public writeup: still verify the TTPs you care about, but skip ahead to
campaign mapping and reporting. No need to re-discover what's known.

## Triage Output Format

For each sample, produce a triage card like this and save it as `triage.md` next to the
sample:

```markdown
# Triage Card — <filename>

## Identification
- Filename: sample.exe
- File type: PE32+ executable (GUI) Intel x86-64
- Size: 286720 bytes
- Compiled: 2024-09-15 08:32:11Z (timestamp 0x66E59F4B)

## Hashes
- MD5:    ...
- SHA1:   ...
- SHA256: ...
- imphash: ...
- ssdeep: ...
- TLSH:   ...

## Public lookups
- VirusTotal: 47/72 detections, first seen 2024-09-15
- MalwareBazaar: tagged "RedLine" "stealer"
- ANY.RUN: 1 public submission, behavior matches

## Packer / Compiler
- Packer: None detected (Detect It Easy: "Microsoft Visual C++")
- Compiler: MSVC 19.39 (Visual Studio 2022)
- Sections:
  .text   vsize=0x3000 rawsize=0x3200 ent=6.42
  .rdata  vsize=0x1800 rawsize=0x1800 ent=5.21
  .data   vsize=0x800  rawsize=0x600  ent=4.85
  .rsrc   vsize=0x8000 rawsize=0x8000 ent=5.85

## Imports (high signal)
- VirtualAllocEx, WriteProcessMemory, CreateRemoteThread — INJECTION
- InternetOpenA, InternetOpenUrlA, HttpSendRequestA — HTTP C2
- IsDebuggerPresent, CheckRemoteDebuggerPresent — ANTI-DEBUG

## Strings (high signal)
- "http://updates.example.com/c2?id=%s&key=%d"
- "Global\\{A3F8...-8B2E...}" (mutex GUID)
- "C:\\Users\\evil\\source\\repos\\RedLine\\build\\Release\\RedLine.pdb"

## Routing decision
- ⚠️ Known RedLine variant, family-matched by ssdeep + PDB path
- → proceed to Phase 2 with focus on C2 protocol + config decryption
- → skip dynamic analysis unless user requests (well-known family)
- → expect anti-sandbox checks in entry routine
```

This card goes into the report's "Sample Identification" + "Triage Findings" sections later.
