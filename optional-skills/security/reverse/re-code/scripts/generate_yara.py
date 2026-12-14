#!/usr/bin/env python3
"""
generate_yara.py — Scaffold a YARA rule from a PE sample.

Produces a YARA rule template with the sample's hash, sections, imports,
and high-signal strings pre-populated. The model still needs to fill in the
condition and validate false-positive risk.

Usage:
    python generate_yara.py sample.exe --author "Analyst" --description "Detects RedLine"
    python generate_yara.py sample.exe -o rule.yar --campaign "RedLine 2024-Q3"

Requires: pefile (pip install pefile)

Author: re-code skill
License: MIT
"""

import os
import sys
import argparse
import datetime

try:
    import pefile
except ImportError:
    print("[!] pefile not installed. Install with: pip install pefile", file=sys.stderr)
    sys.exit(1)


def get_sample_info(path):
    pe = pefile.PE(path, fast_load=False)
    imphash = pe.get_imphash() if hasattr(pe, 'get_imphash') else None

    # Sections
    sections = []
    for s in pe.sections:
        name = s.Name.rstrip(b'\x00').decode('latin-1', 'replace')
        sections.append({
            'name': name,
            'vsize': s.Misc_VirtualSize,
            'rsize': s.SizeOfRawData,
        })

    # Imports (high-signal only)
    interesting_imports = []
    if hasattr(pe, 'DIRECTORY_ENTRY_IMPORT'):
        high_signal = {
            'VirtualAlloc', 'VirtualAllocEx', 'VirtualProtect',
            'WriteProcessMemory', 'CreateRemoteThread', 'NtCreateThreadEx',
            'LoadLibraryA', 'LoadLibraryW', 'GetProcAddress',
            'CreateProcessW', 'CreateProcessA',
            'RegSetValueExA', 'RegSetValueExW',
            'OpenSCManagerA', 'CreateServiceA',
            'InternetOpenA', 'InternetOpenUrlA', 'HttpSendRequestA',
            'WinHttpOpen', 'WinHttpOpenRequest', 'WinHttpSendRequest',
            'WSAStartup', 'socket', 'connect', 'send', 'recv',
            'CryptDecrypt', 'CryptUnprotectData',
            'BCryptDecrypt',
            'IsDebuggerPresent', 'CheckRemoteDebuggerPresent',
            'NtQueryInformationProcess', 'MiniDumpWriteDump',
        }
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            for imp in entry.imports:
                if imp.name:
                    name = imp.name.decode('latin-1', 'replace') if isinstance(imp.name, bytes) else imp.name
                    if name in high_signal:
                        interesting_imports.append(name)

    # PDB path
    pdb_path = None
    try:
        for d in getattr(pe, 'DIRECTORY_ENTRY_DEBUG', []):
            if hasattr(d, 'entry') and hasattr(d.entry, 'PdbFileName'):
                pdb_path = d.entry.PdbFileName.rstrip(b'\x00').decode('utf-8', errors='replace')
                break
    except Exception:
        pass

    # Compile time
    compile_ts = pe.FILE_HEADER.TimeDateStamp
    compile_dt = datetime.datetime.fromtimestamp(
        compile_ts, tz=datetime.UTC).isoformat().replace('+00:00', 'Z')

    # Machine / bitness
    machine = pe.FILE_HEADER.Machine
    is_64bit = machine == 0x8664
    is_32bit = machine == 0x14c
    is_dll = bool(pe.FILE_HEADER.Characteristics & 0x2000)

    return {
        'path': path,
        'size': os.path.getsize(path),
        'imphash': imphash,
        'sections': sections,
        'interesting_imports': sorted(set(interesting_imports)),
        'pdb_path': pdb_path,
        'compile_dt': compile_dt,
        'compile_ts': compile_ts,
        'is_64bit': is_64bit,
        'is_32bit': is_32bit,
        'is_dll': is_dll,
    }


def extract_candidate_strings(path, max_count=15, min_len=10, max_len=200):
    """Extract printable ASCII strings, return high-signal candidates."""
    import re
    with open(path, 'rb') as f:
        data = f.read(min(2*1024*1024, os.path.getsize(path)))

    pattern = re.compile(rb'[\x20-\x7e]{%d,%d}' % (min_len, max_len))
    candidates = []
    seen = set()

    # Categories of high-signal strings
    categories = [
        ('pdb',        re.compile(r'.*\.pdb$', re.IGNORECASE)),
        ('url',        re.compile(r'https?://', re.IGNORECASE)),
        ('ip',         re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')),
        ('mutex',      re.compile(r'(?:Global\\|Local\\)[^\s"\'<>]+', re.IGNORECASE)),
        ('registry',   re.compile(r'(?:HKEY_|HKLM|HKCU|SOFTWARE\\\\|CurrentVersion\\\\)', re.IGNORECASE)),
        ('user_agent', re.compile(r'Mozilla/[0-9]', re.IGNORECASE)),
        ('powershell', re.compile(r'powershell', re.IGNORECASE)),
        ('cmd',        re.compile(r'(?:cmd\.exe|schtasks|sc\.exe|netsh)', re.IGNORECASE)),
        ('path_win',   re.compile(r'[A-Za-z]:\\\\[^\s"\'<>]+', re.IGNORECASE)),
        ('path_unix',  re.compile(r'/(?:usr|etc|var|tmp|home|root)/', re.IGNORECASE)),
    ]

    for raw in pattern.findall(data):
        try:
            s = raw.decode('ascii', errors='replace')
        except Exception:
            continue

        if s in seen:
            continue

        # Skip very generic strings
        if len(s) < min_len:
            continue

        for cat, pat in categories:
            if pat.search(s):
                # Heuristic: only include if the string is reasonably specific
                # (avoid common Windows / compiler boilerplate)
                if cat == 'path_win' and ('WINDOWS\\SYSTEM32' in s.upper() or 'PROGRAM FILES' in s.upper()):
                    continue
                if cat == 'user_agent' and 'Mozilla/5.0 (Windows NT' in s and len(s) < 80:
                    # Generic Mozilla UA — skip unless it has something extra
                    if 'Custom' in s or 'Update' in s or 'Agent' in s:
                        pass
                    else:
                        continue

                candidates.append({'category': cat, 'value': s})
                seen.add(s)
                break

        if len(candidates) >= max_count:
            break

    return candidates


def render_yara_rule(info, candidates, metadata):
    """Build the YARA rule text."""
    rule_name = metadata.get('rule_name') or f"Malware_Rule_{datetime.datetime.now().strftime('%Y%m%d')}"
    lines = []
    lines.append(f"rule {rule_name} {{")
    lines.append("    meta:")
    lines.append(f'        author          = "{metadata.get("author", "Anonymous")}"')
    lines.append(f'        date            = "{datetime.date.today().isoformat()}"')
    lines.append(f'        description     = "{metadata.get("description", "")}"')
    if metadata.get('reference'):
        lines.append(f'        reference       = "{metadata["reference"]}"')
    if metadata.get('tlp'):
        lines.append(f'        tlp             = "{metadata["tlp"]}"')
    if metadata.get('malware_family'):
        lines.append(f'        malware_family  = "{metadata["malware_family"]}"')
    if metadata.get('campaign'):
        lines.append(f'        campaign        = "{metadata["campaign"]}"')
    lines.append(f'        sample_sha256   = "{metadata.get("sample_sha256", "")}"')
    lines.append(f'        sample_compile_time = "{info["compile_dt"]}"')
    lines.append("")
    lines.append("    strings:")
    lines.append("        // High-signal strings automatically extracted from the sample.")
    lines.append("        // REVIEW EACH: some may be packer/boilerplate and should be removed.")
    lines.append("        // Strings should be distinctive enough to NOT fire on benign software.")
    lines.append("")

    if info['pdb_path']:
        # PDB paths are usually strong attribution signals; escape backslashes for YARA
        pdb_escaped = info['pdb_path'].replace('\\', '\\\\')
        lines.append(f'        $pdb = "{pdb_escaped}"')
        lines.append("")

    seen = set()
    for i, cand in enumerate(candidates, 1):
        v = cand['value']
        if v in seen:
            continue
        seen.add(v)

        # Escape backslashes and quotes for YARA string literals
        v_escaped = v.replace('\\', '\\\\').replace('"', '\\"')

        # Truncate very long strings (YARA has limits)
        if len(v_escaped) > 200:
            v_escaped = v_escaped[:200]
            suffix = '_trunc'
        else:
            suffix = ''

        cat_name = cand['category']
        string_name = f"${cat_name}{i}{suffix}"
        lines.append(f'        {string_name} = "{v_escaped}"')

    lines.append("")
    lines.append("    condition:")
    lines.append("        // YARA's PE module gives us strong constraints — use them.")
    lines.append("        uint16(0) == 0x5A4D and                  // MZ header (PE file)")
    lines.append(f"        filesize < {info['size'] * 2} and          // sample is {info['size']} bytes; allow 2x variance")

    if info['is_64bit']:
        lines.append("        pe.is_64bit() and")
    elif info['is_32bit']:
        lines.append("        pe.is_32bit() and")

    if info['imphash']:
        lines.append(f'        pe.imphash() == "{info["imphash"]}" and  // REVIEW: imphash is very specific;')
        lines.append("                                          // may be too narrow, consider OR-ing with string match")

    # Build the string condition
    if info['pdb_path']:
        lines.append("        (")
        lines.append("            $pdb or")
        lines.append("            (")
        # If we have at least 2 candidate strings, require 2
        if len(seen) >= 2:
            string_names = [f"${cand['category']}{i}" for i, cand in enumerate(candidates, 1)
                            if cand['value'] in seen]
            if len(string_names) >= 2:
                lines.append(f"                {string_names[0]} and {string_names[1]}")
            else:
                lines.append(f"                {string_names[0] if string_names else 'any of them'}")
        else:
            lines.append("            any of them")
        lines.append("            )")
        lines.append("        )")
    else:
        lines.append("        (")
        string_names = [f"${cand['category']}{i}" for i, cand in enumerate(candidates, 1)
                        if cand['value'] in seen]
        if len(string_names) >= 2:
            lines.append(f"            {string_names[0]} and {string_names[1]}")
        elif string_names:
            lines.append(f"            {string_names[0]}")
        else:
            lines.append("            any of them")
        lines.append("        )")
    lines.append("")
    lines.append("        // TODO(analyst):")
    lines.append("        // 1. Test this rule against a clean corpus (Windows install, common apps).")
    lines.append("        // 2. Tighten condition to reduce false positives if needed.")
    lines.append("        // 3. Verify imphash isn't too narrow (may miss variants).")
    lines.append("        // 4. Add 'not pe.imphash()' exclusions for known-benign imphashes that collide.")
    lines.append("}")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description="Scaffold a YARA rule from a PE sample")
    parser.add_argument('sample', help='Path to PE file to generate a YARA rule for')
    parser.add_argument('--author', '-a', help='Author name (for YARA meta)', default='Analyst')
    parser.add_argument('--description', '-d', help='Rule description', required=True)
    parser.add_argument('--reference', '-r', help='Reference URL or path', default='')
    parser.add_argument('--tlp', help='TLP level (white/green/amber/red)', default='amber')
    parser.add_argument('--malware-family', '-m', help='Malware family name', default='')
    parser.add_argument('--campaign', '-c', help='Campaign name', default='')
    parser.add_argument('--rule-name', '-n', help='Rule name (default: auto-generated)', default='')
    parser.add_argument('--sample-sha256', help='Sample SHA256 (for meta)', default='')
    parser.add_argument('--output', '-o', help='Output YARA file path (default: stdout)',
                        default=None)
    args = parser.parse_args()

    if not os.path.exists(args.sample):
        print(f"[!] Sample not found: {args.sample}", file=sys.stderr)
        sys.exit(1)

    try:
        info = get_sample_info(args.sample)
    except Exception as e:
        print(f"[!] Error analyzing sample: {e}", file=sys.stderr)
        sys.exit(1)

    candidates = extract_candidate_strings(args.sample)
    if not candidates and not info['pdb_path']:
        print("[!] No high-signal strings or PDB path found. Rule may be too weak.", file=sys.stderr)

    metadata = {
        'author':          args.author,
        'description':     args.description,
        'reference':       args.reference,
        'tlp':             args.tlp,
        'malware_family':  args.malware_family,
        'campaign':        args.campaign,
        'rule_name':       args.rule_name,
        'sample_sha256':   args.sample_sha256,
    }

    yara_rule = render_yara_rule(info, candidates, metadata)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(yara_rule + '\n')
        print(f"[+] YARA rule written to {args.output}", file=sys.stderr)
        print("[+] Review the rule, especially the 'TODO(analyst):' section.", file=sys.stderr)
    else:
        print(yara_rule)


if __name__ == '__main__':
    main()
