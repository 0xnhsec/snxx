#!/usr/bin/env python3
"""
xor_config_extractor.py — Brute-force simple XOR-encoded config blobs.

Handles the most common embedded-config scheme in malware: a blob XORed with
a single byte, or with a repeating multi-byte key you already know. Scores
candidate decodes by printable ratio + embedded IOC hits (URLs, IPs, paths).

Usage:
    python xor_config_extractor.py sample.bin                        # single-byte brute
    python xor_config_extractor.py sample.bin --key 2b7e151628aed2a6 # known hex key
    python xor_config_extractor.py sample.bin --offset 0x1a000 --length 0x800
    python xor_config_extractor.py sample.bin --top 20 --min-len 6

Notes:
    - Scoring runs on a window (default first 4096 bytes of the blob), then
      the top candidates are fully decoded. Keeps 256-pass brute force fast
      even on multi-MB files.
    - NOT for crypto-grade configs (AES, RC4, VMProtect'd blobs) — see
      references/static-analysis.md and references/dynamic-analysis.md.

Author: re-code skill
License: MIT
"""

import sys
import os
import re
import argparse

IOC_PATTERNS = {
    'URL':      re.compile(r'https?://[^\s"\'<>]+', re.IGNORECASE),
    'IP':       re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'),
    'DOMAIN':   re.compile(r'\b(?:[a-zA-Z0-9-]{2,}\.)+'
                           r'(?:com|net|org|io|ru|cn|top|xyz|online|site|info|cc|me)\b',
                           re.IGNORECASE),
    'WIN_PATH': re.compile(r'[A-Za-z]:[\\/][^\s"\'<>]+'),
    'REGISTRY': re.compile(r'(?:HKEY_[A-Z_]+|HKLM\\|HKCU\\|SOFTWARE\\|SYSTEM\\)'
                           r'[^\s"\'<>]+', re.IGNORECASE),
    'UNIX_PATH': re.compile(r'/(?:usr|etc|var|tmp|bin|sbin|lib|opt)/[^\s"\'<>]+'),
    'MUTEX':    re.compile(r'(?:Global\\|Local\\)[^\s"\'<>]+', re.IGNORECASE),
    'CMD':      re.compile(r'(?i)\b(?:cmd\.exe|powershell|schtasks|wget|tftp|'
                           r'curl|/bin/sh|chmod)\b'),
}

PRINTABLE = re.compile(rb'[\x20-\x7e\r\n\t]')
BASE64ISH = re.compile(r'[A-Za-z0-9+/=]{24,}')


def xor_bytes(data, key_bytes):
    """XOR data with a repeating key."""
    klen = len(key_bytes)
    return bytes(b ^ key_bytes[i % klen] for i, b in enumerate(data))


def printable_ratio(data):
    if not data:
        return 0.0
    hits = sum(len(PRINTABLE.findall(chunk)) for chunk in
               (data[i:i+4096] for i in range(0, len(data), 4096)))
    return hits / max(1, len(data))


def find_best_run(text, min_len):
    """Longest run of mostly-printable content in a decoded string."""
    best = ''
    for m in re.finditer(rf'[\x20-\x7e\r\n\t]{{{min_len},}}', text):
        if len(m.group(0)) > len(best):
            best = m.group(0)
    return best


def score_decode(data):
    """Score a decoded blob: printable ratio + weighted IOC hits."""
    if not data:
        return 0.0, {}
    ratio = printable_ratio(data[:8192])
    try:
        text = data.decode('ascii', errors='ignore')
    except Exception:
        return ratio, {}
    iocs = {}
    for cat, pat in IOC_PATTERNS.items():
        hits = sorted(set(pat.findall(text)))
        if hits:
            iocs[cat] = hits[:10]
    score = ratio * 100 + sum(len(v) * 40 for v in iocs.values())
    return score, iocs


def sanitize(text, max_len=200):
    return ''.join(c if 32 <= ord(c) < 127 or c in '\r\n\t' else '.' for c in text[:max_len])


def brute_single_byte(data, window, min_len, top_n):
    """Try all 256 single-byte XOR keys, rank by score."""
    w = data[:window]
    candidates = []
    for key in range(256):
        if key == 0 and printable_ratio(w) < 0.95:
            # key=0 (identity) only meaningful if the blob is already plaintext
            continue
        dec = bytes(b ^ key for b in w)
        text = dec.decode('ascii', errors='ignore')
        run = find_best_run(text, min_len)
        if not run:
            continue
        score, iocs = score_decode(run.encode('ascii', errors='ignore'))
        candidates.append({
            'key': key,
            'score': score,
            'run': run,
            'iocs': iocs,
            'run_len': len(run),
        })
    candidates.sort(key=lambda c: c['score'], reverse=True)
    return candidates[:top_n]


def decode_known_key(data, key_hex):
    """Decode the full blob with a user-supplied hex key."""
    try:
        key_bytes = bytes.fromhex(key_hex)
    except ValueError:
        print(f"[!] Invalid hex key: {key_hex}", file=sys.stderr)
        sys.exit(1)
    if not key_bytes:
        print("[!] Empty key", file=sys.stderr)
        sys.exit(1)
    dec = xor_bytes(data, key_bytes)
    score, iocs = score_decode(dec)
    return key_bytes, dec, score, iocs


def render_single_byte(candidates, path, offset, full_len):
    lines = []
    lines.append(f"# XOR Single-Byte Brute Force — {os.path.basename(path)}")
    lines.append("")
    lines.append(f"- Blob: offset {offset:#x}, length {full_len:#x} bytes")
    lines.append(f"- Candidates shown: {len(candidates)}")
    lines.append("")
    lines.append("| Rank | Key (hex) | Score | Run len | IOC hits | Preview |")
    lines.append("|---|---|---|---|---|---|")
    for i, c in enumerate(candidates, 1):
        ioc_str = ', '.join(f"{k}:{len(v)}" for k, v in c['iocs'].items()) or '-'
        preview = sanitize(c['run'][:120]).replace('|', '\\|')
        lines.append(f"| {i} | 0x{c['key']:02x} | {c['score']:.1f} | {c['run_len']} "
                     f"| {ioc_str} | `{preview}` |")
    lines.append("")
    if candidates and candidates[0]['iocs']:
        best = candidates[0]
        lines.append(f"## Best candidate (key 0x{best['key']:02x})")
        lines.append("")
        for cat, hits in best['iocs'].items():
            lines.append(f"- **{cat}:**")
            for h in hits:
                lines.append(f"  - `{h}`")
        lines.append("")
        lines.append("Validate by decoding the FULL blob with this key "
                     "(--key <hex>) and confirming the structure makes sense "
                     "in the disassembly. Statically inferred — confirm with "
                     "dynamic analysis before treating as ground truth.")
        lines.append("")
    if candidates and BASE64ISH.search(candidates[0]['run']):
        lines.append("- NOTE: best candidate looks like base64 — layer a base64 "
                     "decode on top of the XOR output before giving up.")
        lines.append("")
    return '\n'.join(lines)


def render_known_key(key_bytes, dec, score, iocs, path, offset):
    lines = []
    lines.append(f"# XOR Decode with Known Key — {os.path.basename(path)}")
    lines.append("")
    lines.append(f"- Blob: offset {offset:#x}, length {len(dec):#x} bytes")
    lines.append(f"- Key ({len(key_bytes)} bytes): `{key_bytes.hex()}`")
    lines.append(f"- Score: {score:.1f} (printable ratio + IOC weighted)")
    lines.append("")
    if iocs:
        lines.append("## IOCs in decode")
        lines.append("")
        for cat, hits in iocs.items():
            lines.append(f"- **{cat}:**")
            for h in hits:
                lines.append(f"  - `{h}`")
        lines.append("")
    lines.append("## Decoded preview (first 4 KB, sanitized)")
    lines.append("")
    lines.append("```")
    lines.append(sanitize(dec.decode('ascii', errors='ignore'), 4096))
    lines.append("```")
    lines.append("")
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description="Brute-force XOR-encoded config blobs")
    ap.add_argument('path', help='Path to binary sample')
    ap.add_argument('--key', help='Known hex key (repeating XOR) — skips brute force',
                    default=None)
    ap.add_argument('--offset', type=lambda x: int(x, 0), default=0,
                    help='Blob start offset (default 0, accepts 0x... form)')
    ap.add_argument('--length', type=lambda x: int(x, 0), default=None,
                    help='Blob length in bytes (default: to EOF)')
    ap.add_argument('--window', type=lambda x: int(x, 0), default=4096,
                    help='Scoring window for brute force (default 4096)')
    ap.add_argument('--min-len', dest='min_len', type=int, default=6,
                    help='Minimum printable run length to consider (default 6)')
    ap.add_argument('--top', type=int, default=10,
                    help='Show top N candidates (default 10)')
    ap.add_argument('--output', '-o', default=None,
                    help='Write Markdown report to file (default: stdout)')
    args = ap.parse_args()

    if not os.path.exists(args.path):
        print(f"[!] File not found: {args.path}", file=sys.stderr)
        sys.exit(1)

    size = os.path.getsize(args.path)
    off = min(args.offset, size)
    end = size if args.length is None else min(args.offset + args.length, size)
    with open(args.path, 'rb') as f:
        f.seek(off)
        data = f.read(max(0, end - off))

    if not data:
        print("[!] Empty blob (check --offset/--length)", file=sys.stderr)
        sys.exit(1)

    if args.key:
        key_bytes, dec, score, iocs = decode_known_key(data, args.key)
        report = render_known_key(key_bytes, dec, score, iocs, args.path, off)
    else:
        candidates = brute_single_byte(data, args.window, args.min_len, args.top)
        report = render_single_byte(candidates, args.path, off, len(data))

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"[+] Report written to {args.output}", file=sys.stderr)
    else:
        print(report)


if __name__ == '__main__':
    main()
