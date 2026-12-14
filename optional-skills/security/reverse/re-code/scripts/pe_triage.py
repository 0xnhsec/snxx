#!/usr/bin/env python3
"""
pe_triage.py — Quick triage for Windows PE files.

Runs file-type, hashes, section info, imports, exports, entropy, and
high-signal strings (ASCII + UTF-16LE wide) on a PE file. Output is
Markdown-friendly.

Usage:
    python pe_triage.py <path-to-pe>
    python pe_triage.py <path-to-pe> --output triage.md

Requires: pefile (pip install pefile)
Optional: ssdeep (pip install ssdeep), tlsh (pip install python-tlsh)

Author: re-code skill
License: MIT
"""

import sys
import os
import hashlib
import math
import collections
import datetime
import argparse
import re
from pathlib import Path

try:
    import pefile
except ImportError:
    print("[!] pefile not installed. Install with: pip install pefile", file=sys.stderr)
    sys.exit(1)

try:
    import ssdeep
    HAVE_SSDEEP = True
except ImportError:
    HAVE_SSDEEP = False

try:
    import tlsh
    HAVE_TLSH = True
except ImportError:
    HAVE_TLSH = False


def file_hashes(path):
    """Compute MD5, SHA1, SHA256 of a file."""
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            md5.update(chunk)
            sha1.update(chunk)
            sha256.update(chunk)
    return {
        'md5':    md5.hexdigest(),
        'sha1':   sha1.hexdigest(),
        'sha256': sha256.hexdigest(),
    }


def ssdeep_hash(path):
    if not HAVE_SSDEEP:
        return None
    try:
        return ssdeep.hash_from_file(path)
    except Exception:
        return None


def tlsh_hash(path):
    if not HAVE_TLSH:
        return None
    try:
        with open(path, 'rb') as f:
            return tlsh.hash(f.read())
    except Exception:
        return None


def section_entropy(section_bytes):
    """Compute Shannon entropy of a byte buffer."""
    if not section_bytes:
        return 0.0
    counter = collections.Counter(section_bytes)
    length = len(section_bytes)
    entropy = 0.0
    for count in counter.values():
        p = count / length
        entropy -= p * math.log2(p)
    return entropy


def interesting_strings(lines):
    """Categorize already-decoded text lines into high-signal IOC categories.

    Accepts decoded lines from both ASCII and UTF-16LE (wide) extraction.
    NOTE: these regexes run against decoded string content, so ONE literal
    backslash in the sample (C:\\Windows) is matched by \\\\ in the regex.
    An earlier revision used \\\\\\\\ (two literal backslashes) and silently
    missed every real Windows path — do not reintroduce that.
    """
    categories = {
        'URL':         re.compile(r'https?://[^\s"\'<>]+', re.IGNORECASE),
        'IP':          re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'),
        'File_Windows': re.compile(r'[A-Za-z]:[\\/][^\s"\'<>]+'),
        'File_Unix':   re.compile(r'/(?:usr|etc|var|tmp|home|root|bin|sbin|lib|opt)/[^\s"\'<>]+'),
        'Registry':    re.compile(r'(?:HKEY_[A-Z_]+|HKLM\\|HKCU\\|HKCR\\|HKU\\|SOFTWARE\\|SYSTEM\\|CurrentVersion\\)[^\s"\'<>]+', re.IGNORECASE),
        'Mutex':       re.compile(r'(?:Global\\|Local\\)[^\s"\'<>]+', re.IGNORECASE),
        'PDB':         re.compile(r'.*\.pdb$', re.IGNORECASE),
        'Email':       re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'),
        'PowerShell':  re.compile(r'powershell', re.IGNORECASE),
        'CmdExe':      re.compile(r'cmd\.exe|schtasks|sc\.exe|netsh', re.IGNORECASE),
    }

    results = {cat: [] for cat in categories}
    for text in lines:
        if not text:
            continue
        for cat, pat in categories.items():
            if pat.search(text):
                results[cat].append(text)
                break

    # Dedup
    for cat in results:
        results[cat] = sorted(set(results[cat]))[:50]  # Cap at 50 per category
    return results


def extract_strings(path, max_size=10*1024*1024):
    """Extract printable ASCII strings from a file."""
    size = os.path.getsize(path)
    if size > max_size:
        # Limit to first max_size bytes for very large files
        with open(path, 'rb') as f:
            data = f.read(max_size)
    else:
        with open(path, 'rb') as f:
            data = f.read()
    pattern = re.compile(rb'[\x20-\x7e]{8,200}')
    return pattern.findall(data)


def extract_wide_strings(path, max_size=10*1024*1024):
    """Extract UTF-16LE (wide) strings from a file.

    Most Windows API strings (paths, registry keys, commands, user agents)
    live in UTF-16LE — ASCII-only extraction misses roughly half the useful
    IOCs in a typical malware sample.
    """
    size = os.path.getsize(path)
    if size > max_size:
        with open(path, 'rb') as f:
            data = f.read(max_size)
    else:
        with open(path, 'rb') as f:
            data = f.read()
    # UTF-16LE encoding of printable ASCII = printable byte followed by \x00
    pattern = re.compile(rb'(?:[\x20-\x7e]\x00){8,200}')
    return [m.decode('utf-16-le', errors='replace') for m in pattern.findall(data)]


def analyze_pe(path):
    """Full PE analysis: hashes, sections, imports, exports, entropy, strings."""
    pe = pefile.PE(path, fast_load=False)

    # Hashes
    hashes = file_hashes(path)
    imphash = pe.get_imphash() if hasattr(pe, 'get_imphash') else None

    # Section info
    sections = []
    for s in pe.sections:
        name = s.Name.rstrip(b'\x00').decode('latin-1', 'replace')
        raw_data = s.get_data() if hasattr(s, 'get_data') else b''
        ent = section_entropy(raw_data) if raw_data else 0.0
        sections.append({
            'name': name,
            'vsize': s.Misc_VirtualSize,
            'rsize': s.SizeOfRawData,
            'entropy': ent,
            'characteristics': s.Characteristics,
        })

    # Imports
    imports = []
    if hasattr(pe, 'DIRECTORY_ENTRY_IMPORT'):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll_name = entry.dll.decode('latin-1', 'replace') if isinstance(entry.dll, bytes) else str(entry.dll)
            for imp in entry.imports:
                if imp.name:
                    imports.append({'dll': dll_name, 'name': imp.name.decode('latin-1', 'replace') if isinstance(imp.name, bytes) else imp.name})
                else:
                    imports.append({'dll': dll_name, 'name': f'ord_{imp.ordinal:#x}'})

    # Exports
    exports = []
    if hasattr(pe, 'DIRECTORY_ENTRY_EXPORT'):
        for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            if exp.name:
                exports.append({'name': exp.name.decode('latin-1', 'replace') if isinstance(exp.name, bytes) else exp.name,
                                'address': exp.address})

    # Header info
    compile_ts = pe.FILE_HEADER.TimeDateStamp
    compile_dt = (datetime.datetime.fromtimestamp(compile_ts, tz=datetime.UTC)
                  .isoformat().replace('+00:00', 'Z'))
    machine = pe.FILE_HEADER.Machine
    machine_name = {0x14c: 'i386 (32-bit)', 0x8664: 'x86-64 (64-bit)',
                    0x1c0: 'ARM Thumb', 0xaa64: 'ARM64'}.get(machine, f'Unknown (0x{machine:x})')
    ep_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    image_base = pe.OPTIONAL_HEADER.ImageBase
    is_dll = bool(pe.FILE_HEADER.Characteristics & 0x2000)
    is_executable = bool(pe.FILE_HEADER.Characteristics & 0x0002)

    # PDB path (if present)
    pdb_path = None
    try:
        for d in getattr(pe, 'DIRECTORY_ENTRY_DEBUG', []):
            if hasattr(d, 'entry') and hasattr(d.entry, 'PdbFileName'):
                pdb_path = d.entry.PdbFileName.rstrip(b'\x00').decode('utf-8', errors='replace')
                break
    except Exception:
        pass

    # High-signal strings (ASCII + UTF-16LE wide)
    ascii_lines = [s.decode('ascii', errors='replace') for s in extract_strings(path)]
    wide_lines = extract_wide_strings(path)
    interesting = interesting_strings(ascii_lines + wide_lines)

    return {
        'path': path,
        'size': os.path.getsize(path),
        'machine': machine_name,
        'is_dll': is_dll,
        'is_executable': is_executable,
        'compile_timestamp': compile_ts,
        'compile_datetime': compile_dt,
        'entry_point_rva': ep_rva,
        'image_base': image_base,
        'hashes': hashes,
        'imphash': imphash,
        'sections': sections,
        'imports': imports,
        'exports': exports,
        'pdb_path': pdb_path,
        'strings': interesting,
    }


def packer_hints(sections, imports):
    """Heuristic packer detection from section names and import count."""
    section_names = [s['name'].lower() for s in sections]
    hints = []

    if 'upx0' in section_names and 'upx1' in section_names:
        hints.append('UPX (UPX0/UPX1 sections present)')
    if any(n.startswith('.vmp') for n in section_names):
        hints.append('VMProtect (.vmp* sections)')
    if any(n.startswith('.themida') for n in section_names):
        hints.append('Themida (.themida section)')
    if any(n.startswith('.aspack') for n in section_names):
        hints.append('ASPack (.aspack section)')
    if any(n.startswith('.enigma') for n in section_names):
        hints.append('Enigma Protector (.enigma* sections)')
    if any(n.startswith('.mpress') for n in section_names):
        hints.append('MPRESS (.MPRESS* sections)')

    # Heuristic: very few imports + high entropy sections
    if len(imports) < 10 and any(s['entropy'] > 7.0 for s in sections):
        if not hints:
            hints.append('Possible packer (few imports + high entropy section)')

    # Heuristic: low entropy .text section + high entropy other section
    text_section = next((s for s in sections if s['name'] == '.text'), None)
    if text_section and text_section['entropy'] < 5.0:
        for s in sections:
            if s['name'] != '.text' and s['entropy'] > 7.0:
                if not hints:
                    hints.append('Possible packer (low-entropy .text + high-entropy other section)')
                break

    return hints if hints else ['None detected (no packer signatures in section names)']


def import_signals(imports):
    """Identify high-signal imports and tag them."""
    signals = {
        'INJECTION': ['VirtualAllocEx', 'WriteProcessMemory', 'CreateRemoteThread',
                       'NtCreateThreadEx', 'QueueUserAPC', 'NtMapViewOfSection',
                       'SetWindowsHookExW', 'RtlCreateUserThread'],
        'PERSISTENCE_REG': ['RegSetValueExA', 'RegSetValueExW', 'RegCreateKeyExA',
                            'RegCreateKeyExW'],
        'PERSISTENCE_SVC': ['OpenSCManagerA', 'OpenSCManagerW', 'CreateServiceA',
                            'CreateServiceW', 'ChangeServiceConfigA', 'ChangeServiceConfigW'],
        'C2_HTTP': ['InternetOpenA', 'InternetOpenW', 'InternetOpenUrlA',
                    'InternetOpenUrlW', 'HttpSendRequestA', 'HttpSendRequestW',
                    'WinHttpOpen', 'WinHttpOpenRequest', 'WinHttpSendRequest'],
        'C2_SOCKET': ['WSAStartup', 'socket', 'connect', 'send', 'recv', 'WSASend',
                       'WSARecv', 'DnsQuery_A', 'gethostbyname'],
        'CRYPTO': ['CryptAcquireContext', 'CryptDecrypt', 'CryptEncrypt', 'CryptImportKey',
                    'BCryptOpenAlgorithmProvider', 'BCryptDecrypt', 'BCryptEncrypt'],
        'ANTI_DEBUG': ['IsDebuggerPresent', 'CheckRemoteDebuggerPresent',
                        'NtQueryInformationProcess', 'NtSetInformationThread',
                        'OutputDebugStringA'],
        'LSASS_DUMP': ['MiniDumpWriteDump'],
        'DPAPI': ['CryptUnprotectData', 'CryptProtectData'],
    }

    found = {cat: [] for cat in signals}
    for imp in imports:
        name = imp['name']
        for cat, names in signals.items():
            if name in names:
                found[cat].append(name)
                break

    return {cat: sorted(set(names)) for cat, names in found.items() if names}


def render_markdown(result):
    """Render analysis as Markdown."""
    lines = []
    lines.append(f"# Triage Card — {os.path.basename(result['path'])}")
    lines.append("")
    lines.append("## Identification")
    lines.append(f"- **Path:** `{result['path']}`")
    lines.append(f"- **Size:** {result['size']} bytes ({result['size']:#x})")
    lines.append(f"- **Architecture:** {result['machine']}")
    lines.append(f"- **Type:** {'DLL' if result['is_dll'] else 'Executable'}")
    lines.append(f"- **Compiled:** {result['compile_datetime']} (timestamp {result['compile_timestamp']:#x})")
    lines.append(f"- **Entry point RVA:** {result['entry_point_rva']:#x}")
    lines.append(f"- **Image base:** {result['image_base']:#x}")
    lines.append("")

    lines.append("## Hashes")
    lines.append(f"- **MD5:** `{result['hashes']['md5']}`")
    lines.append(f"- **SHA1:** `{result['hashes']['sha1']}`")
    lines.append(f"- **SHA256:** `{result['hashes']['sha256']}`")
    if result['imphash']:
        lines.append(f"- **imphash:** `{result['imphash']}`")
    if HAVE_SSDEEP:
        sd = ssdeep_hash(result['path'])
        if sd:
            lines.append(f"- **ssdeep:** `{sd}`")
    if HAVE_TLSH:
        tl = tlsh_hash(result['path'])
        if tl:
            lines.append(f"- **TLSH:** `{tl}`")
    lines.append("")

    lines.append("## Public Lookups")
    lines.append(f"- VirusTotal: https://www.virustotal.com/gui/search/{result['hashes']['sha256']}")
    lines.append(f"- MalwareBazaar: https://bazaar.abuse.ch/sample/{result['hashes']['sha256']}/")
    lines.append(f"- ANY.RUN: https://app.any.run/search?hash={result['hashes']['sha256']}")
    lines.append(f"- MalShare: https://malshare.com/sample.php?action=search&query={result['hashes']['sha256']}")
    lines.append("")

    lines.append("## Packer / Compiler Hints")
    hints = packer_hints(result['sections'], result['imports'])
    for h in hints:
        lines.append(f"- {h}")
    lines.append("")

    if result['pdb_path']:
        lines.append("## Build Artifacts")
        lines.append(f"- **PDB path:** `{result['pdb_path']}`")
        lines.append("")

    lines.append("## Section Layout")
    lines.append("| Section | Virtual Size | Raw Size | Entropy |")
    lines.append("|---|---|---|---|")
    for s in result['sections']:
        lines.append(f"| `{s['name']}` | {s['vsize']:#x} | {s['rsize']:#x} | {s['entropy']:.2f} |")
    lines.append("")

    lines.append("## High-Signal Imports")
    sigs = import_signals(result['imports'])
    if sigs:
        for cat, names in sigs.items():
            lines.append(f"- **{cat}:** {', '.join(names)}")
    else:
        lines.append("- (no high-signal imports detected)")
    lines.append("")

    if result['imports']:
        lines.append(f"## Imports (total {len(result['imports'])})")
        # Group by DLL
        by_dll = {}
        for imp in result['imports']:
            by_dll.setdefault(imp['dll'], []).append(imp['name'])
        for dll in sorted(by_dll):
            lines.append(f"- `{dll}`: {', '.join(sorted(set(by_dll[dll]))[:20])}{'...' if len(by_dll[dll]) > 20 else ''}")
        lines.append("")

    if result['exports']:
        lines.append(f"## Exports ({len(result['exports'])})")
        for e in result['exports'][:30]:
            lines.append(f"- `{e['name']}` @ {e['address']:#x}")
        if len(result['exports']) > 30:
            lines.append(f"- ... ({len(result['exports']) - 30} more)")
        lines.append("")

    lines.append("## Interesting Strings")
    for cat, strs in result['strings'].items():
        if strs:
            lines.append(f"### {cat}")
            for s in strs[:20]:
                lines.append(f"- `{s}`")
            if len(strs) > 20:
                lines.append(f"- ... ({len(strs) - 20} more)")
            lines.append("")

    lines.append("## Routing Suggestions")
    suggestions = []
    if any('UPX' in h or 'MPRESS' in h for h in hints):
        suggestions.append("- Sample is packed → see `references/unpacking.md` for unpacking strategy.")
    if sigs.get('ANTI_DEBUG'):
        suggestions.append("- Sample has anti-debug imports → expect ScyllaHide / Frida bypasses in dynamic phase.")
    if sigs.get('C2_HTTP') or sigs.get('C2_SOCKET'):
        suggestions.append("- Sample has C2-capability imports → check `references/c2-reversing.md` for protocol analysis.")
    if sigs.get('PERSISTENCE_REG') or sigs.get('PERSISTENCE_SVC'):
        suggestions.append("- Sample has persistence imports → check `references/persistence.md` for vector identification.")
    if sigs.get('DPAPI') or sigs.get('LSASS_DUMP'):
        suggestions.append("- Sample has credential access imports → check `references/credential-extraction.md`.")
    if not suggestions:
        suggestions.append("- No specific routing suggestions; proceed with standard static deep dive.")
    lines.extend(suggestions)
    lines.append("")

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description="Quick triage for Windows PE files")
    parser.add_argument('path', help='Path to PE file')
    parser.add_argument('--output', '-o', help='Output file path (default: stdout)',
                        default=None)
    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"[!] File not found: {args.path}", file=sys.stderr)
        sys.exit(1)

    try:
        result = analyze_pe(args.path)
    except pefile.PEFormatError as e:
        print(f"[!] Not a valid PE file: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[!] Error analyzing file: {e}", file=sys.stderr)
        sys.exit(1)

    markdown = render_markdown(result)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(markdown)
        print(f"[+] Triage card written to {args.output}", file=sys.stderr)
    else:
        print(markdown)


if __name__ == '__main__':
    main()
