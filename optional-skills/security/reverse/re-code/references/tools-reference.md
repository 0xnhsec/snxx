# Tools Reference — Quick Command Guide

This is a quick-reference cheat sheet for the common commands in each tool. Use it when
you know *what* you want to do and need the *command*.

## Triage & Identification

### file

```bash
file sample.exe
# Output: PE32+ executable (GUI) x86-64, for MS Windows, 6 sections
```

### Detect It Easy (diec)

```bash
diec sample.exe                # Quick: packer + compiler detection
diec -d sample.exe             # Deep scan
```

### binwalk (firmware)

```bash
binwalk firmware.bin           # Identify embedded signatures
binwalk -e firmware.bin        # Extract
binwalk -e -M firmware.bin     # Extract recursively (multiple layers)
binwalk -A firmware.bin        # Architecture scan
binwalk -E firmware.bin        # Entropy scan (high entropy = compressed/encrypted)
```

### readelf (ELF)

```bash
readelf -h sample              # Header
readelf -l sample              # Program headers
readelf -S sample              # Section headers
readelf -d sample              # Dynamic section
readelf -s sample              # Symbol table
readelf -p .comment sample     # String dump of a section
```

### objdump

```bash
objdump -x sample              # All headers
objdump -d sample              # Disassemble (all)
objdump -d -M intel sample      # Disassemble (Intel syntax)
objdump -D -b binary -m i386:x86-64 -M intel shellcode.bin  # Disassemble raw blob
objdump -T sample              # Dynamic symbols (ELF)
objdump -p sample              # Private headers
```

### pefile (Python)

```python
import pefile
pe = pefile.PE('sample.exe')
print(pe.FILE_HEADER.Machine)            # 0x14c = i386, 0x8664 = x64
print(pe.FILE_HEADER.TimeDateStamp)       # Compile timestamp
print(pe.OPTIONAL_HEADER.AddressOfEntryPoint)  # Entry point RVA
print(pe.get_imphash())                   # Import hash
for section in pe.sections:
    name = section.Name.rstrip(b'\x00').decode('latin-1', 'replace')
    print(f'{name}: vsize={section.Misc_VirtualSize:#x} raw={section.SizeOfRawData:#x}')
print(pe.DIRECTORY_ENTRY_IMPORT)          # Imports
```

### strings

```bash
strings -n 8 sample.exe                     # Strings with min length 8
strings -e l -n 8 sample.exe                # UTF-16 LE (Windows API)
strings -e b -n 8 sample.exe                # UTF-16 BE
strings -t x -n 8 sample.exe                # With offset in hex
strings -t d -n 8 sample.exe                # With offset in decimal
```

### ssdeep / tlsh

```bash
ssdeep sample.exe > sample.exe.ssdeep
tlsh sample.exe   # if installed
```

## Disassembly & Decompilation

### IDA Pro / Hex-Rays

**Keyboard shortcuts:**

- `Space` — toggle graph view
- `G` — go to address
- `X` — xref (cross-reference)
- `N` — rename function/variable
- `Y` — set type
- `T` — set struct type
- `D` — convert to data
- `C` — convert to code
- `A` — convert to ASCII string
- `M` — set as enum member
- `U` — undefine
- `/` — add comment (regular)
- `Ins` — add comment (multi-line)
- `Ctrl+W` — save database
- `F5` — decompile (Hex-Rays)
- `Shift+F5` — load type library
- `Alt+F7` — run IDAPython script

**Useful built-in:**

```
idaapi.get_func(ea).start_ea              # Function start
idautils.Functions()                     # All functions
idc.get_func_name(ea)                     # Function name at ea
idc.set_name(ea, "new_name")              # Rename
idc.set_cmt(ea, "comment", 0)             # Add comment
idautils.XrefsTo(ea)                      # Cross-references to address
```

### Ghidra

**Headless analysis:**

```bash
# no-tmp: ok — example Ghidra project directory, not Snxx runtime scratch
analyzeHeadless /tmp/ghidra_project my_project -import sample.exe \
  -postScript analyze_all.py \
  -scriptPath /path/to/scripts
```

**Useful Java API (in Ghidra Script editor):**

```java
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;

DecompInterface decomp = new DecompInterface();
decomp.openProgram(currentProgram);
decomp.decompileFunction(currentFunction, 60, null);
String c_code = decomp.getDecompiledFunction().getC();
```

**GhidraPy (Python API):**

```python
from ghidra.program.model.listing import Function
from ghidra.app.decompiler import DecompInterface

fm = currentProgram.getFunctionManager()
decomp = DecompInterface()
decomp.openProgram(currentProgram)

for f in fm.getFunctions(True):
    result = decomp.decompileFunction(f, 30, None)
    if result and result.getDecompiledFunction():
        print(f.getName(), '->', result.getDecompiledFunction().getC()[:500])
```

### radare2 / rizin

```bash
r2 -A sample.exe            # Open with auto-analysis
r2 -AA sample.exe           # Auto-analysis (full, slower)
r2 -c 'aaa; afl; pdf @ main' sample.exe   # Script mode

# Inside r2:
aaa                         # Auto-analyze
afl                         # List all functions
pdf @ main                  # Print disassembly of function
pdf @ sym.FuncName
pd 50 @ 0x401000            # Print 50 instructions
axt sym.imp.VirtualAlloc    # Find xrefs to VirtualAlloc
s 0x401000                  # Seek to address
V                           # Visual mode
VV                          # Graph mode
?v 0x401000 + 0x10          # Math (offset calc)
is                          # Imports
iE                          # Exports
iz                          # Strings (in data)
izz                         # Strings (search all sections)
iz~http                     # Filter strings for "http"
iS                          # Sections
iS~.text                    # Filter for .text section
iI                          # Info (PE/ELF header info)
ie                          # Entry point
px 100 @ 0x401000          # Hex dump 100 bytes

# Decompile (with r2ghidra plugin):
pdg @ main                  # Ghidra decompile
# Or with retdec:
pdd @ main                  # RetDec decompile

# Save analysis project:
Pr project_name
# Load project:
Po project_name
```

### Binary Ninja

```python
# Python API
import binaryninja as bn

bv = bn.BinaryViewType.get_view_of_file('sample.exe')

# Iterate all functions
for f in bv.functions:
    print(f.name, hex(f.start))

# Decompile a function
func = bv.get_function_at(0x401000)
hlil = func.hlil
for instr in hlil.instructions:
    print(instr)

# Find imports
for sym in bv.symbols.values():
    if 'VirtualAlloc' in sym.full_name:
        print(sym.full_name, hex(sym.address))
```

## Dynamic Analysis

### x64dbg

**Useful plugins:**

- **Scylla** — IAT rebuild after unpacking
- **ScyllaHide** — anti-anti-debug (set profile per packer)
- **xAnalyzer** — auto-comment disassembly
- **TitanHide** — kernel-mode anti-anti-debug

**Workflow:**

1. Open the binary in x64dbg (F3 to open file)
2. Set breakpoints on common APIs (bp VirtualAlloc, bp VirtualProtect, bp
   WriteProcessMemory, bp CreateProcessW)
3. Run (F9)
4. Step through (F8 step over, F7 step into, F10 to skip)
5. Right-click on memory → Follow in Disassembler → set execution breakpoint
6. Right-click on memory → Dump Memory to File (after unpacking)
7. Open Scylla → select process → set OEP → IAT AutoSearch → Get Imports → Fix
   Dump → save unpacked file

### Frida

```bash
# Install:
pip install frida frida-tools

# Quick trace:
frida-trace -i "CreateProcessW" -i "WriteProcessMemory" -i "VirtualAllocEx" \
  -i "InternetOpen*" -i "WinHttp*" -i "RegSetValue*" -- sample.exe

# Spawn with script:
frida -f C:\\path\\to\\sample.exe -l trace.js

# Attach to running process:
frida -n sample.exe -l trace.js

# List installed apps (mobile):
frida-ps -Uai

# List running processes on attached device:
frida-ps -U

# Quick hook script template:
frida -p <pid> --eval "Interceptor.attach(Module.getExportByName('kernel32.dll', 'VirtualAlloc'), { onEnter: function (args) { console.log('VirtualAlloc size=' + args[1]); } })"
```

### Frida script templates

```javascript
// Hook all imports of a module
var imports = Module.enumerateImports('sample.exe');
imports.forEach(function(imp) {
    if (imp.type === 'function') {
        Interceptor.attach(imp.address, {
            onEnter: function (args) {
                console.log('[+] ' + imp.name);
            }
        });
    }
});

// Hook LoadLibraryA and log requested DLL
var LoadLibraryA = Module.getExportByName('kernel32.dll', 'LoadLibraryA');
Interceptor.attach(LoadLibraryA, {
    onEnter: function (args) {
        console.log('[LoadLibraryA] ' + args[0].readCString());
    }
});

// Hook WriteProcessMemory and dump buffer
var WriteProcessMemory = Module.getExportByName('kernel32.dll', 'WriteProcessMemory');
Interceptor.attach(WriteProcessMemory, {
    onEnter: function (args) {
        var size = args[3].toInt32();
        console.log('[WriteProcessMemory] target=' + args[0] + ' addr=' + args[1] + ' size=' + size);
        if (size > 0 && size < 4096) {
            console.log(hexdump(args[2], { length: Math.min(64, size) }));
        }
    }
});

// Hook socket + connect to capture C2 endpoints
var connect = Module.getExportByName('ws2_32.dll', 'connect');
Interceptor.attach(connect, {
    onEnter: function (args) {
        var sa = args[1];
        var family = sa.readU16();
        if (family === 2) {  // AF_INET
            var port = (sa.add(2).readU8() << 8) | sa.add(3).readU8();
            var ip = sa.add(4).readU8() + '.' + sa.add(5).readU8() + '.' + sa.add(6).readU8() + '.' + sa.add(7).readU8();
            console.log('[connect] ' + ip + ':' + port);
        }
    }
});

// Hook InternetOpenUrl and capture URLs
var InternetOpenUrlA = Module.getExportByName('wininet.dll', 'InternetOpenUrlA');
if (InternetOpenUrlA) {
    Interceptor.attach(InternetOpenUrlA, {
        onEnter: function (args) {
            console.log('[InternetOpenUrlA] ' + args[1].readCString());
        }
    });
}

// Hook send/recv and dump
var send = Module.getExportByName('ws2_32.dll', 'send');
Interceptor.attach(send, {
    onEnter: function (args) {
        var buf = args[1];
        var len = args[2].toInt32();
        console.log('[send size=' + len + ']');
        if (len < 1024) console.log(hexdump(buf, { length: len }));
    }
});

// Hook CryptoAPI decryption
var CryptDecrypt = Module.getExportByName('advapi32.dll', 'CryptDecrypt');
Interceptor.attach(CryptDecrypt, {
    onLeave: function (retval) {
        if (retval.toInt32() !== 0) {
            console.log('[CryptDecrypt] returned success');
        }
    }
});
```

### Wireshark / tcpdump

```bash
# Capture (Linux/macOS):
sudo tcpdump -i any -w capture.pcap host <vm-ip>

# Capture (Windows, with Wireshark):
# - Select VM adapter
# - Capture filter: host <vm-ip>
# - Display filter examples:
#   http.request.uri contains "api"
#   tls.handshake.extensions_server_name contains "evil"
#   dns.qry.name contains "evil"
#   ip.addr == 192.0.2.45
#   tcp.port == 443 && ip.src == 192.0.2.45
#   http.request.method == POST && http.host contains "evil"
#   frame contains "Mozilla/5.0 ... CustomUpdate"

# TLS decryption:
# - Set SSLKEYLOGFILE environment variable on the analysis VM:
#   set SSLKEYLOGFILE=C:\sslkeys.log
# - In Wireshark: Edit > Preferences > Protocols > TLS > (Pre)-Master-Secret log filename
#   -> set to captured keys file

# Display packets for a specific TCP stream:
#   tcp.stream eq 0

# Follow a TCP stream in Wireshark:
#   Right-click packet > Follow > TCP Stream

# Decode a specific protocol (e.g., custom protocol on port 12345):
#   Right-click packet > Decode As > Add protocol

# Export specific packets:
#   File > Export Specified Packets > Displayed
```

### mitmproxy

```bash
mitmweb -p 8080 --mode regular --set ssl_insecure=true

# Web UI at http://localhost:8081
# On VM: set HTTP proxy to <mitm-host>:8080
# Install mitm CA cert at mitm.it (in VM browser)
```

### INetSim

```bash
# Simulate network services for malware analysis
# /etc/inetsim/inetsim.conf — configure
inetsim

# Logs to /var/log/inetsim/
```

### FakeNet-NG

```bash
# /path/to/FakeNet-NG/FakeNet-NG.exe (Windows)
# Config: /path/to/FakeNet-NG/fakenet.cfg
# Logs DNS / HTTP / TCP / UDP connections
```

## Symbolic Execution & Emulation

### angr

```python
import angr
proj = angr.Project('sample.exe', auto_load_libs=False)
state = proj.factory.entry_state()
simgr = proj.factory.simulation_manager(state)

# Find a specific output, avoid another
simgr.explore(find=lambda s: b'Success' in s.posix.dumps(1),
              avoid=lambda s: b'Fail' in s.posix.dumps(1))

if simgr.found:
    s = simgr.found[0]
    print(f'Input that triggers success: {s.posix.dumps(0)}')
```

### unicorn

```python
from unicorn import *
from unicorn.x86_const import *

mu = Uc(UC_ARCH_X86, UC_MODE_32)
mu.mem_map(0x100000, 2 * 1024 * 1024)
mu.mem_write(0x100000, b'\x90\x90\x90\xc3')  # NOP; NOP; NOP; RET
mu.reg_write(UC_X86_REG_ESP, 0x200000)
mu.emu_start(0x100000, 0x100000 + 4)
print(f'EIP after emulation: {hex(mu.reg_read(UC_X86_REG_EIP))}')

# Hook every instruction:
def hook_code(uc, addr, size, user):
    print(f'  0x{addr:08x}')
mu.hook_add(UC_HOOK_CODE, hook_code)
```

### capstone (disassembly library)

```python
from capstone import *

md = Cs(CS_ARCH_X86, CS_MODE_64)
code = b'\x55\x48\x89\xe5\x48\x89\x7d\xf8\x48\x89\x75\xf0\x8b\x45\x08'
for ins in md.disasm(code, 0x1000):
    print(f'0x{ins.address:x}:  {ins.bytes.hex()}    {ins.mnemonic} {ins.op_str}')
```

### keystone (assembly library)

```python
from keystone import *

ks = Ks(KS_ARCH_X86, KS_MODE_64)
code, _ = ks.asm("mov rax, 0x1234; ret")
print(bytes(code).hex())
# 48c7c034120000c3
```

## IoT / Firmware

### binwalk (extract + entropy)

```bash
binwalk -e firmware.bin                # Extract
binwalk -E firmware.bin                # Entropy plot
binwalk -e -M firmware.bin             # Recursive extract
binwalk -A firmware.bin                # Architecture scan
```

### unsquashfs

```bash
unsquashfs squashfs-root.img           # Extracts to squashfs-root/
```

### jefferson

```bash
jefferson jffs2_image                  # Extract JFFS2
```

### QEMU user-mode

```bash
# ARM binary:
qemu-arm-static -L _firmware.bin.extracted/ ./bin/busybox

# MIPS big-endian binary:
qemu-mips-static -L _firmware.bin.extracted/ ./bin/busybox

# MIPS little-endian binary:
qemu-mipsel-static -L _firmware.bin.extracted/ ./bin/busybox

# With strace:
qemu-mips-static -strace ./bin/busybox

# With gdbserver (for debugging):
qemu-mips-static -g 12345 -L _firmware.bin.extracted/ ./bin/busybox
# Then connect from another terminal: gdb-multiarch -ex "target remote :12345"
```

### QEMU full-system

```bash
# Emulate ARM firmware:
qemu-system-arm -M versatilepb -m 128M -kernel zImage -dtc versatile-pb.dtb \
  -append "root=/dev/ram console=ttyAMA0" -nographic

# Emulate MIPS firmware:
qemu-system-mips -M malta -m 128M -kernel vmlinux -append "root=/dev/sda1 console=ttyS0" \
  -hda disk.img -nographic

# Network with TAP:
qemu-system-mips -M malta -m 128M -kernel vmlinux -append "..." \
  -netdev tap,id=net0,ifname=tap0 -device e1000,netdev=net0
```

### firmwalker

```bash
# Scan extracted filesystem for sensitive files
./firmwalker.sh _firmware.bin.extracted/
```

## Threat Intel Lookups

### VirusTotal

```bash
# CLI (if vt-cli installed):
vt file <sha256>              # File lookup
vt domain <domain>            # Domain lookup
vt url <url>                  # URL lookup

# API (Python):
import requests
API_KEY = "..."
r = requests.get(f'https://www.virustotal.com/api/v3/files/{sha256}',
                 headers={'x-apikey': API_KEY})
print(r.json())
```

### MalwareBazaar

```bash
# Upload sample:
curl -X POST https://mb-api.abuse.ch/api/v1/ \
  -F "sample=@/path/to/sample.exe" \
  -F "tags=redline"

# Download:
curl -X POST https://mb-api.abuse.ch/api/v1/ \
  -d "query=get_file&sha256_hash=<sha256>"

# Query:
curl -X POST https://mb-api.abuse.ch/api/v1/ \
  -d "query=get_info&hash=<sha256>"
```

### ANY.RUN

```
Web interface: https://app.any.run
- Search by hash, domain, behavior
- Watch task playback (interactive)
- Download IOCs as CSV
```

### Shodan

```bash
# Search for C2 infrastructure:
shodan search 'org:"Example-Actor Hosting" port:443'
shodan host <ip>
shodan domain <domain>

# SSL cert search:
shodan search 'ssl.cert.subject.cn:*.evil.com'
```

### AbuseIPDB

```bash
curl "https://api.abuseipdb.com/api/v2/check?ipAddress=<ip>" \
  -H "Key: $ABUSEIPDB_KEY" -H "Accept: application/json"
```

## Useful Pipelines

### Static triage pipeline

```bash
# Run on a sample:
hash=$(sha256sum sample.exe | awk '{print $1}')
file sample.exe
strings -n 8 sample.exe | wc -l
diec sample.exe
python -c "import pefile; pe=pefile.PE('sample.exe'); print(pe.get_imphash())"
# Then look up hash on VirusTotal / MalwareBazaar
```

### Dynamic analysis pipeline

```bash
# Set up VM with sysmon + Wireshark
# Snapshot VM
# Run sample in VM
# Wait 5 minutes
# Capture logs:
#   - Sysmon: Event Log -> Microsoft-Windows-Sysmon/Operational
#   - Wireshark: capture.pcap
#   - procmon: PM.trace
# Revert VM to snapshot
# Analyze:
#   - Sysmon: query for sample.exe activity
#   - Wireshark: filter for VM IP
#   - procmon: filter for sample.exe
```

### YARA test pipeline

```bash
# Test rule against clean corpus:
yara -r my_rule.yar /usr/bin/        # Linux binaries
yara -r my_rule.yar /c/Windows/      # Windows install
yara -r my_rule.yar /c/Program\ Files/

# Test rule against malicious corpus:
yara -r my_rule.yar /malware/corpus/  # Known malware samples

# Verbose output for debugging:
yara -s my_rule.yar sample.exe        # -s shows matching strings
yara -m my_rule.yar sample.exe        # -m shows meta
```

### Sigma translation

```bash
# Translate to Splunk SPL:
sigmac -t splunk my_rule.yml

# Translate to Elasticsearch Query:
sigmac -t es-qs my_rule.yml

# Translate to Kibana KQL:
sigmac -t kibana my_rule.yml

# Translate to QRadar AQL:
sigmac -t qradar my_rule.yml

# Translate to Microsoft Sentinel:
sigmac -t ala-rule my_rule.yml
```
