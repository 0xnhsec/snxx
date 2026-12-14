#!/usr/bin/env python3
"""
elf_triage.py — Quick triage for Linux ELF files (incl. IoT/firmware binaries).

Pure-stdlib ELF parser (no pyelftools / no external deps): header, sections +
entropy, dynamic libraries, imports/exports, hashes, high-signal strings
(ASCII + UTF-16LE), IoT/firmware hints (busybox, watchdog, uClibc), and
anti-debug signals (ptrace). Mirrors pe_triage.py output format.

Usage:
    python elf_triage.py <path-to-elf>
    python elf_triage.py <path-to-elf> --output triage.md

Author: re-code skill
License: MIT
"""

import sys
import os
import struct
import hashlib
import math
import collections
import argparse
import re
from pathlib import Path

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

# --- ELF constants -----------------------------------------------------------

SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_DYNAMIC = 6
SHT_NOBITS = 8
SHT_DYNSYM = 11

SHF_EXECINSTR = 0x4

ELF_CLASSES = {1: 'ELF32', 2: 'ELF64'}
ELF_DATA = {1: 'little-endian', 2: 'big-endian'}
ELF_OSABI = {0: 'System V', 1: 'HP-UX', 2: 'NetBSD', 3: 'Linux',
             6: 'Solaris', 9: 'FreeBSD', 12: 'OpenBSD'}
ELF_TYPES = {0: 'ET_NONE', 1: 'ET_REL (relocatable)', 2: 'ET_EXEC (executable)',
             3: 'ET_DYN (PIE / shared)', 4: 'ET_CORE'}

ELF_MACHINES = {
    0x02: 'SPARC', 0x03: 'Intel i386 (32-bit)', 0x08: 'MIPS',
    0x0E: 'MIPS RS3 (big-endian)', 0x14: 'PowerPC', 0x15: 'PowerPC64',
    0x16: 'S390', 0x28: 'ARM', 0x2A: 'SuperH (SH4)', 0x32: 'IA-64',
    0x3E: 'x86-64 (64-bit)', 0xB7: 'AArch64 (ARM64)', 0xF3: 'RISC-V',
    0x5E: 'Xtensa',
}

# IoT-relevant architectures — the ones firmware dumps actually contain
IOT_MACHINES = {0x08, 0x0E, 0x28, 0x2A, 0x5E, 0x14}

DT_NEEDED = 1


# --- Helpers -----------------------------------------------------------------

def file_hashes(path):
    """Compute MD5, SHA1, SHA256 of a file."""
    md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            md5.update(chunk)
            sha1.update(chunk)
            sha256.update(chunk)
    return {'md5': md5.hexdigest(), 'sha1': sha1.hexdigest(),
            'sha256': sha256.hexdigest()}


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


def read_file(path, max_size=10*1024*1024):
    """Read file bytes (capped) for string extraction."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        return f.read(max_size) if size > max_size else f.read()


def extract_ascii_strings(data, min_length=6, max_length=200):
    # min_length=6: short strings like "busybox" (7 chars) are meaningful in
    # IoT samples; only category-matched lines reach the report, so the extra
    # noise costs nothing.
    pattern = re.compile(rb'[\x20-\x7e]{%d,%d}' % (min_length, max_length))
    return [m.decode('ascii', errors='replace') for m in pattern.findall(data)]


def extract_wide_strings(data):
    """UTF-16LE strings (rare on ELF, cheap to check)."""
    pattern = re.compile(rb'(?:[\x20-\x7e]\x00){8,200}')
    return [m.decode('utf-16-le', errors='replace') for m in pattern.findall(data)]


# --- ELF parsing (pure struct, endian/class aware) ----------------------------

class ELFError(Exception):
    pass


def parse_elf(path):
    """Parse ELF header, sections, dynamic info, symbols. Raises ELFError."""
    with open(path, 'rb') as f:
        data = f.read()

    if len(data) < 64 or data[:4] != b'\x7fELF':
        raise ELFError('not an ELF file (bad magic)')

    ei_class, ei_data = data[4], data[5]
    if ei_class not in ELF_CLASSES or ei_data not in ELF_DATA:
        raise ELFError('unknown EI_CLASS/EI_DATA')
    endian = '<' if ei_data == 1 else '>'
    is64 = (ei_class == 2)

    ei_osabi = data[7]

    if is64:
        fmt = endian + 'HHIQQQIHHHHHH'
        shdr_fmt = endian + 'IIQQQQIIQQ'
        sym_fmt = endian + 'IBBHQQ'
        dyn_fmt = endian + 'qQ'
        shdr_size = 64
    else:
        fmt = endian + 'HHIIIIIHHHHHH'
        shdr_fmt = endian + 'IIIIIIIIII'
        sym_fmt = endian + 'IIIBBH'
        dyn_fmt = endian + 'iI'
        shdr_size = 40

    (e_type, e_machine, _e_version, e_entry, _e_phoff, e_shoff, e_flags,
     _e_ehsize, _e_phentsize, _e_phnum, e_shentsize, e_shnum,
     e_shstrndx) = struct.unpack_from(fmt, data, 16)

    # --- Section headers
    sections = []
    if e_shoff and e_shnum:
        try:
            for i in range(e_shnum):
                off = e_shoff + i * (e_shentsize or shdr_size)
                if off + shdr_size > len(data):
                    break
                vals = struct.unpack_from(shdr_fmt, data, off)
                sections.append(dict(zip(
                    ['name_idx', 'type', 'flags', 'addr', 'offset', 'size',
                     'link', 'info', 'addralign', 'entsize'], vals)))
        except struct.error:
            raise ELFError('truncated section table')

    def cstr(blob, off):
        end = blob.find(b'\x00', off)
        if end == -1:
            end = len(blob)
        return blob[off:end].decode('latin-1', 'replace')

    # Section names
    shstrtab = b''
    if e_shstrndx < len(sections):
        s = sections[e_shstrndx]
        shstrtab = data[s['offset']:s['offset'] + s['size']]
    for s in sections:
        s['name'] = cstr(shstrtab, s['name_idx']) if shstrtab else ''

    # --- Entropy per PROGBITS section
    for s in sections:
        if s['type'] == SHT_PROGBITS and s['size']:
            raw = data[s['offset']:s['offset'] + s['size']]
            s['entropy'] = section_entropy(raw) if raw else 0.0
        else:
            s['entropy'] = 0.0

    # --- Dynamic section → DT_NEEDED libraries
    needed = []
    dynstr = b''
    dyn_idx = next((i for i, s in enumerate(sections)
                    if s['type'] == SHT_DYNAMIC), None)
    if dyn_idx is not None:
        ds = sections[dyn_idx]
        if ds['link'] < len(sections):
            ls = sections[ds['link']]
            dynstr = data[ls['offset']:ls['offset'] + ls['size']]
        off = ds['offset']
        end = ds['offset'] + ds['size']
        entry_size = struct.calcsize(dyn_fmt)
        while off + entry_size <= end:
            d_tag, d_val = struct.unpack_from(dyn_fmt, data, off)
            off += entry_size
            if d_tag == 0:
                break
            if d_tag == DT_NEEDED and dynstr:
                needed.append(cstr(dynstr, d_val))

    # --- Dynamic symbols (imports = undefined, exports = defined)
    imports, exports = [], []
    dynsym = next((s for s in sections if s['type'] == SHT_DYNSYM), None)
    if dynsym and dynsym['link'] < len(sections):
        strtab = sections[dynsym['link']]
        strblob = data[strtab['offset']:strtab['offset'] + strtab['size']]
        sym_size = struct.calcsize(sym_fmt)
        off = dynsym['offset']
        end = dynsym['offset'] + dynsym['size']
        while off + sym_size <= end:
            st_name, _st_info, _st_other, st_shndx, _st_value, _st_size = \
                struct.unpack_from(sym_fmt, data, off)
            off += sym_size
            name = cstr(strblob, st_name) if strblob else ''
            if not name:
                continue
            if st_shndx == 0:
                imports.append(name)          # undefined → import
            else:
                exports.append(name)          # defined → export
        # NOBITS sections inflate nothing; loop is bounded by section size.

    return {
        'class': ELF_CLASSES[ei_class],
        'data': ELF_DATA[ei_data],
        'osabi': ELF_OSABI.get(ei_osabi, f'0x{ei_osabi:x}'),
        'e_type': ELF_TYPES.get(e_type, f'0x{e_type:x}'),
        'e_type_raw': e_type,
        'machine_id': e_machine,
        'machine': ELF_MACHINES.get(e_machine, f'Unknown (0x{e_machine:x})'),
        'entry': e_entry,
        'flags': e_flags,
        'sections': sections,
        'needed': needed,
        'imports': imports,
        'exports': exports,
        'filesize': len(data),
    }


# --- Signal analysis ----------------------------------------------------------

IMPORT_SIGNALS = {
    'ANTI_DEBUG': ['ptrace'],
    'NETWORK': ['socket', 'connect', 'bind', 'listen', 'accept', 'send',
                'recv', 'sendto', 'recvfrom', 'inet_addr', 'inet_aton',
                'inet_ntoa', 'gethostbyname', 'gethostbyaddr', 'res_query',
                'setsockopt', 'socketpair'],
    'PROCESS': ['fork', 'vfork', 'execve', 'execvp', 'system', 'popen',
                'clone', 'posix_spawn'],
    'FILE_OPS': ['fopen', 'open64', 'unlink', 'remove', 'chmod', 'mount',
                 'umount', 'mknod', 'unlinkat'],
    'DAEMON': ['daemon', 'setsid', 'syslog', 'openlog'],
    'MEM_HINT': ['mmap', 'mprotect'],  # self-modifying / runtime unpacking
}


def import_signals(imports):
    found = {cat: [] for cat in IMPORT_SIGNALS}
    for name in imports:
        for cat, names in IMPORT_SIGNALS.items():
            if name in names:
                found[cat].append(name)
                break
    return {cat: sorted(set(n)) for cat, n in found.items() if n}


def interesting_strings(lines):
    """Categorize decoded string lines — ELF/Unix/IoT flavor.

    Same escaping rule as pe_triage.py: patterns run on DECODED text.
    """
    categories = {
        'URL':              re.compile(r'https?://[^\s"\'<>]+', re.IGNORECASE),
        'IP':               re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'),
        'Credential_Hints': re.compile(r'/etc/(?:passwd|shadow|group|gshadow)'
                                       r'|\broot:[^:\s]*:', re.IGNORECASE),
        'File_Unix':        re.compile(r'/(?:usr|etc|var|tmp|home|root|bin|sbin'
                                       r'|lib|opt|proc|sys|dev|mnt|media|run)/'
                                       r'[^\s"\'<>]+'),
        'IoT_Hints':        re.compile(r'busybox|uClibc|buildroot|OpenWrt|'
                                       r'/dev/watchdog|/dev/mtd|tftp\b|wget\b|'
                                       r'selfrep|firmware|uboot', re.IGNORECASE),
        'Anti_Debug':       re.compile(r'ptrace|TracerPid|/proc/self/status|'
                                       r'\bgdb\b|qemu|IDA\b', re.IGNORECASE),
        'Shell_Hints':      re.compile(r'/bin/(?:ba|da|z|a)?sh\b|sh -c|'
                                       r'/system/bin/sh', re.IGNORECASE),
        'Crypto_Hints':     re.compile(r'\bAES\b|\bRC4\b|base64|mbedtls|'
                                       r'OpenSSL|ChaCha|Salsa', re.IGNORECASE),
        'PDB_Equiv':        re.compile(r'\S+\.(?:pdb|MAP|c|cpp)\b', re.IGNORECASE),
    }
    results = {cat: [] for cat in categories}
    for text in lines:
        if not text:
            continue
        for cat, pat in categories.items():
            if pat.search(text):
                results[cat].append(text)
                break
    for cat in results:
        results[cat] = sorted(set(results[cat]))[:50]
    return results


def iot_hints(parsed, strings):
    """Build IoT/firmware-specific observations."""
    hints = []
    if parsed['machine_id'] in IOT_MACHINES:
        hints.append(f"Architecture {parsed['machine']} is common in router/NAS/CCTV "
                     "firmware — treat as firmware-extracted binary unless proven otherwise.")
    if any('busybox' in s.lower() for s in strings):
        hints.append("busybox string present — either a busybox applet build or a bot "
                     "mimicking embedded tooling (very common in Mirai-family bots).")
    if any('ucolibc' in s.lower() or 'uclibc' in s.lower() for s in strings):
        hints.append("uClibc runtime — binary was compiled against an embedded "
                     "toolchain, confirming firmware origin.")
    if any('/dev/watchdog' in s for s in strings):
        hints.append("References /dev/watchdog — malware may kill the hardware "
                     "watchdog to keep crashed/infected devices alive (Mirai trait).")
    if any('selfrep' in s.lower() for s in strings):
        hints.append("'selfrep' string — typical of worm self-replication loaders.")
    if any(re.search(r'/etc/(?:passwd|shadow)', s) for s in strings):
        hints.append("Hardcoded credential search targets /etc/passwd|shadow — "
                     "check references/credential-extraction.md for default-cred tables.")
    return hints


# --- Markdown rendering -------------------------------------------------------

def render_markdown(parsed, path, strings_by_cat, sigs, iot):
    lines = []
    lines.append(f"# Triage Card — {os.path.basename(path)}")
    lines.append("")
    lines.append("## Identification")
    lines.append(f"- **Path:** `{path}`")
    lines.append(f"- **Size:** {parsed['filesize']} bytes ({parsed['filesize']:#x})")
    lines.append(f"- **Format:** {parsed['class']}, {parsed['data']}, OS ABI {parsed['osabi']}")
    lines.append(f"- **Type:** {parsed['e_type']}")
    lines.append(f"- **Architecture:** {parsed['machine']}")
    lines.append(f"- **Entry point:** {parsed['entry']:#x}")
    lines.append(f"- **ELF flags:** {parsed['flags']:#x}")
    lines.append("")

    hashes = file_hashes(path)
    lines.append("## Hashes")
    lines.append(f"- **MD5:** `{hashes['md5']}`")
    lines.append(f"- **SHA1:** `{hashes['sha1']}`")
    lines.append(f"- **SHA256:** `{hashes['sha256']}`")
    sd, tl = ssdeep_hash(path), tlsh_hash(path)
    if sd:
        lines.append(f"- **ssdeep:** `{sd}`")
    if tl:
        lines.append(f"- **TLSH:** `{tl}`")
    lines.append("")

    lines.append("## Public Lookups")
    lines.append(f"- VirusTotal: https://www.virustotal.com/gui/search/{hashes['sha256']}")
    lines.append(f"- MalwareBazaar: https://bazaar.abuse.ch/sample/{hashes['sha256']}/")
    lines.append(f"- ANY.RUN: https://app.any.run/search?hash={hashes['sha256']}")
    lines.append("")

    lines.append("## Section Layout")
    lines.append("| Section | Type | Size | Entropy | Flags |")
    lines.append("|---|---|---|---|---|")
    for s in parsed['sections'][:30]:
        lines.append(f"| `{s['name'] or '(unnamed)'}` | {s['type']} | {s['size']:#x} "
                     f"| {s['entropy']:.2f} | {s['flags']:#x} |")
    if len(parsed['sections']) > 30:
        lines.append(f"| ... ({len(parsed['sections']) - 30} more) | | | | |")
    lines.append("")

    if parsed['needed']:
        lines.append("## Dynamic Libraries (DT_NEEDED)")
        for lib in parsed['needed'][:20]:
            lines.append(f"- `{lib}`")
        lines.append("")

    sigs_lines = "## High-Signal Imports (dynsym, undefined)"
    lines.append(sigs_lines)
    if sigs:
        for cat, names in sigs.items():
            lines.append(f"- **{cat}:** {', '.join(names)}")
    else:
        lines.append("- (none — either statically linked or stripped)")
    lines.append(f"- Total undefined dynsym entries: {len(parsed['imports'])}")
    lines.append(f"- Total defined dynsym entries: {len(parsed['exports'])}")
    if parsed['exports']:
        sample_exp = ', '.join(parsed['exports'][:15])
        lines.append(f"- Exports (first 15): `{sample_exp}`")
    lines.append("")

    if iot:
        lines.append("## IoT / Firmware Hints")
        for h in iot:
            lines.append(f"- {h}")
        lines.append("")

    lines.append("## Interesting Strings")
    for cat, strs in strings_by_cat.items():
        if strs:
            lines.append(f"### {cat}")
            for s in strs[:20]:
                lines.append(f"- `{s}`")
            if len(strs) > 20:
                lines.append(f"- ... ({len(strs) - 20} more)")
            lines.append("")

    lines.append("## Routing Suggestions")
    sug = []
    if sigs.get('ANTI_DEBUG') or any('Anti_Debug' in c and c['Anti_Debug'] for c in [strings_by_cat]):
        sug.append("- Anti-debug present → plan ptrace/TracerPid bypasses; see "
                   "`references/dynamic-analysis.md`.")
    if sigs.get('NETWORK') or strings_by_cat.get('URL') or strings_by_cat.get('IP'):
        sug.append("- Network-capable → extract C2 config; see `references/c2-reversing.md`.")
    if iot:
        sug.append("- Firmware indicators → set Ghidra base address correctly and read "
                   "`references/static-analysis.md` § Firmware RE; for runtime see "
                   "`references/dynamic-analysis.md` § Firmware emulation (QEMU).")
    if strings_by_cat.get('Credential_Hints'):
        sug.append("- Credential artifacts → see `references/credential-extraction.md`.")
    high_ent = [s for s in parsed['sections']
                if s['entropy'] > 7.0 and s['size'] > 0x100]
    if high_ent:
        sug.append("- High-entropy section(s) " +
                   ", ".join(f"`{s['name'] or hex(s['addr'])}`" for s in high_ent[:3]) +
                   " → possibly packed/encrypted payload; see `references/unpacking.md`.")
    if not sug:
        sug.append("- No specific routing; proceed with standard static deep dive "
                   "(`references/static-analysis.md`).")
    lines.extend(sug)
    lines.append("")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description="Quick triage for ELF files (stdlib-only)")
    parser.add_argument('path', help='Path to ELF file')
    parser.add_argument('--output', '-o', help='Output file path (default: stdout)',
                        default=None)
    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"[!] File not found: {args.path}", file=sys.stderr)
        sys.exit(1)

    try:
        parsed = parse_elf(args.path)
    except ELFError as e:
        print(f"[!] Not a parseable ELF file: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[!] Error analyzing file: {e}", file=sys.stderr)
        sys.exit(1)

    data = read_file(args.path)
    all_lines = extract_ascii_strings(data) + extract_wide_strings(data)
    strings_by_cat = interesting_strings(all_lines)
    sigs = import_signals(parsed['imports'])
    iot = iot_hints(parsed, all_lines)

    markdown = render_markdown(parsed, args.path, strings_by_cat, sigs, iot)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(markdown)
        print(f"[+] Triage card written to {args.output}", file=sys.stderr)
    else:
        print(markdown)


if __name__ == '__main__':
    main()
