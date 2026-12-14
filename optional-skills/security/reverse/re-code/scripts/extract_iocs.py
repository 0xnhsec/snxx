#!/usr/bin/env python3
"""
extract_iocs.py — Extract IOCs from a text/Markdown analysis file.

Pulls network, host, and build-artifact IOCs from a free-text or Markdown
analysis document. Automatically refangs defanged indicators ([.], hxxp,
[:]). Normalizes to MISP-style attribute types and emits CSV + STIX 2.1
bundle.

Usage:
    python extract_iocs.py input.md
    python extract_iocs.py input.md --output-csv iocs.csv
    python extract_iocs.py input.md --output-stix iocs.stix.json
    python extract_iocs.py input.md --output-csv iocs.csv --output-stix iocs.stix.json

Author: re-code skill
License: MIT
"""

import re
import csv
import json
import uuid
import argparse
import os
from datetime import UTC, datetime

# IOC patterns
IPV4_PATTERN = re.compile(r'\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}'
                          r'(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b')
# Filter out common false positives (private IP ranges, broadcast, etc.)
IPV4_FALSE_POSITIVES = {
    '0.0.0.0', '127.0.0.1', '255.255.255.255', '224.0.0.1', '239.255.255.250',
}

DOMAIN_PATTERN = re.compile(
    r'\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.){1,}'
    r'(?:com|net|org|io|co|info|biz|us|uk|ru|cn|de|fr|jp|kr|ir|'
    r'com\.au|co\.uk|co\.jp|com\.cn|com\.ru|net\.cn|org\.uk|me|app|xyz|top|'
    r'online|site|shop|live|store|tech|blog|guru|info|name|pro|tv|ws|mobi|asia|'
    r'aero|cat|coop|jobs|museum|travel|gov|mil|edu|int)\b'
)

URL_PATTERN = re.compile(
    r'(?:https?://|ftp://|file://)'
    r'(?:[a-zA-Z0-9\-._~:/?#\[\]@!$&\'()*+,;=%]+)',
    re.IGNORECASE
)

USER_AGENT_PATTERN = re.compile(
    r'(?:User-Agent[:\s]*)?(Mozilla/[\d.]+\s*\([^)]+\)[^\n]+|curl/[\d.]+|wget/[\d.]+|Python-urllib/[\d.]+|Java/[\d.]+|Go-http-client/[\d.]+|PowerShell/[\d.]+|[A-Za-z]+Update/[\d.]+|Custom[A-Za-z]+/[\d.]+)',
    re.IGNORECASE
)

# Registry patterns (Windows). Handle both single and double backslash (the latter is
# common when Windows paths are escaped in Markdown / JSON / source code).
# NOTE: use with finditer() + group(0). findall() would return only the capture
# group (the hive name) and silently drop the rest of the key path.
# Spaces inside a component are allowed ONLY before an uppercase letter or an
# opening paren — this matches real keys like "...\Windows NT\..." or
# ".../Program Files (x86)/..." without swallowing sentence text like "Run key.".
REGISTRY_PATTERN = re.compile(
    r'\b(?:HKLM|HKCU|HKCR|HKU|HKPD|HKEY_LOCAL_MACHINE|HKEY_CURRENT_USER|'
    r'HKEY_CLASSES_ROOT|HKEY_USERS|HKEY_CURRENT_CONFIG)'
    r'(?:[\\/]+[A-Za-z0-9_.(){}\[\]]+(?:[ ](?-i:[A-Z(])[A-Za-z0-9_.(){}\[\]]*)*)+',
    re.IGNORECASE
)
# Normalize HKLM, HKCU etc. to HKEY_LOCAL_MACHINE form
REGISTRY_NORMALIZE = {
    'hklm': 'HKEY_LOCAL_MACHINE',
    'hkcu': 'HKEY_CURRENT_USER',
    'hkcr': 'HKEY_CLASSES_ROOT',
    'hku': 'HKEY_USERS',
    'hkhcu': 'HKEY_CURRENT_CONFIG',
}

# File paths (Windows + Unix). Handle both single and double backslash separators.
WIN_PATH_PATTERN = re.compile(
    r'[A-Za-z]:\\+(?:[A-Za-z0-9_\-\. ]+\\+)*[A-Za-z0-9_\-\. ]+\.(?:exe|dll|sys|bat|cmd|ps1|vbs|js|lnk|dat|cfg|log|ini|tmp|json|xml|ini|dll)',
    re.IGNORECASE
)
UNIX_PATH_PATTERN = re.compile(
    r'(?:/usr|/etc|/var|/tmp|/home|/root|/bin|/sbin|/lib|/opt|/proc|/sys)/'  # no-tmp: ok — IOC detection pattern, not a scratch path
    r'(?:[A-Za-z0-9_\-\.]+/)*[A-Za-z0-9_\-\.]+'
)

# Mutex / Event patterns. Match Global\ or Local\ prefix with both single and double backslash.
MUTEX_PATTERN = re.compile(
    r'\b(?:Global|Local)\\+[A-Za-z0-9_\-\.{}\-:]+',
    re.IGNORECASE
)
# Also match GUID-style mutexes (already include the {} braces)
MUTEX_GUID_PATTERN = re.compile(
    r'\{[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}'
)

# Hash patterns (length-based)
SHA256_PATTERN = re.compile(r'\b[0-9a-fA-F]{64}\b')
SHA1_PATTERN   = re.compile(r'\b[0-9a-fA-F]{40}\b')
MD5_PATTERN    = re.compile(r'\b[0-9a-fA-F]{32}\b')

# PDB path pattern. Handle both single and double backslash.
PDB_PATTERN = re.compile(
    r'[A-Za-z]:\\+[^\s"\'<>]+\.pdb|/(?:[A-Za-z0-9_\-\.]+/)+[A-Za-z0-9_\-]+\.pdb',
    re.IGNORECASE
)

# Email
EMAIL_PATTERN = re.compile(r'\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b')


def refang(text):
    """Undo common IOC defanging so analyst notes still yield usable IOCs.

    Handles: example[.]com / example(.)com, http[:]//, hxxp://,
    user[@]domain. Analysts routinely defang IOCs in notes and reports;
    without this pass those indicators are invisible to the extractor.
    """
    text = re.sub(r'\[\.\]|\(\.\)|\{\.\}', '.', text)
    text = re.sub(r'\[:\]|\(:\)', ':', text)
    text = re.sub(r'\[@\]|\(@\)', '@', text)
    text = re.sub(r'\bhxxps?\b', 'http', text, flags=re.IGNORECASE)
    text = re.sub(r'\bh\*\*ps?\b', 'http', text, flags=re.IGNORECASE)
    return text


def extract_iocs_from_text(text):
    """Extract all IOCs from text. Returns a normalized dict."""
    # Undo defanging first so patterns can see the real indicators
    text = refang(text)
    iocs = {
        'ipv4': [],
        'domain': [],
        'url': [],
        'user_agent': [],
        'registry': [],
        'file_windows': [],
        'file_unix': [],
        'mutex': [],
        'pdb': [],
        'email': [],
        'sha256': [],
        'sha1': [],
        'md5': [],
    }

    # IPs (filter out obvious false positives)
    for ip in IPV4_PATTERN.findall(text):
        if ip not in IPV4_FALSE_POSITIVES and not ip.startswith('0.') and not ip.startswith('255.255.'):
            iocs['ipv4'].append(ip)

    # Domains (filter out obvious non-domains)
    for dom in DOMAIN_PATTERN.findall(text):
        # Skip if this is part of a URL or a known-benign domain
        if dom.lower() in ('example.com', 'example.org', 'test.com', 'localhost'):
            continue
        iocs['domain'].append(dom.lower())

    # URLs
    for url in URL_PATTERN.findall(text):
        iocs['url'].append(url)

    # User-Agents (filter common ones — keep only those with suspicious additions)
    common_uas = {'curl/7', 'wget/1', 'python-urllib', 'java/'}
    suspicious_ua_markers = ('custom', 'update', 'agent', 'bot', 'scanner', 'malware',
                              'backdoor', 'trojan', 'evil', 'hack', 'sample', 'test',
                              'beacon', 'c2', 'implant')
    for ua in USER_AGENT_PATTERN.findall(text):
        ua_lower = ua.lower()
        # Skip very common / benign UAs
        if any(ua_lower.startswith(c) for c in common_uas):
            continue
        # Mozilla UAs are common — only keep if they have a suspicious addition
        if ua_lower.startswith('mozilla/5.0'):
            if not any(marker in ua_lower for marker in suspicious_ua_markers):
                continue
        iocs['user_agent'].append(ua)

    # Registry keys — finditer() + group(0) so we get the FULL match (hive +
    # subkeys). findall() here returned only the first capture group (hive
    # name), producing useless IOCs like bare "HKEY_CURRENT_USER".
    sep_re = re.compile(r'[\\/]+')
    for m in REGISTRY_PATTERN.finditer(text):
        parts = [p.strip() for p in sep_re.split(m.group(0))]
        parts = [p for p in parts if p]
        if not parts:
            continue
        first_norm = REGISTRY_NORMALIZE.get(parts[0].lower(), parts[0].upper())
        full = first_norm if len(parts) == 1 else first_norm + '\\' + '\\'.join(parts[1:])
        # Trim trailing whitespace/dash artifacts from greedy matching
        # (e.g. "...\\Run -> svhost" must not become "...\\Run -")
        full = re.sub(r'[\s\-]+$', '', full)
        iocs['registry'].append(full)

    # Windows file paths
    for path in WIN_PATH_PATTERN.findall(text):
        iocs['file_windows'].append(path)

    # Unix file paths
    for path in UNIX_PATH_PATTERN.findall(text):
        iocs['file_unix'].append(path)

    # Mutexes — both the Global\ / Local\ prefixed form and bare GUID form.
    # The prefixed form already includes the braces if present in the text.
    for m in MUTEX_PATTERN.findall(text):
        iocs['mutex'].append(m)
    for m in MUTEX_GUID_PATTERN.findall(text):
        # The GUID match already includes the braces; don't add another set.
        if not any(m in existing for existing in iocs['mutex']):
            iocs['mutex'].append(m)

    # PDB paths
    for pdb in PDB_PATTERN.findall(text):
        iocs['pdb'].append(pdb)

    # Emails
    for email in EMAIL_PATTERN.findall(text):
        if not email.endswith(('.example.com', '.test')):
            iocs['email'].append(email.lower())

    # Hashes (with disambiguation)
    for h in SHA256_PATTERN.findall(text):
        if h.lower() not in ('0' * 64, 'f' * 64):
            iocs['sha256'].append(h.lower())
    for h in SHA1_PATTERN.findall(text):
        # Skip if it's part of a SHA256
        if h.lower() not in ('0' * 40, 'f' * 40):
            iocs['sha1'].append(h.lower())
    for h in MD5_PATTERN.findall(text):
        if h.lower() not in ('0' * 32, 'f' * 32):
            iocs['md5'].append(h.lower())

    # Dedup all categories
    for cat, values in list(iocs.items()):
        iocs[cat] = sorted(set(values))

    return iocs


def render_csv(iocs, sample_sha256=None):
    """Render IOCs as CSV. Returns list of rows."""
    rows = []
    # CSV schema: ioc_type, value, confidence, context, first_seen, last_seen, related_ttp, attack_id
    headers = ['ioc_type', 'value', 'confidence', 'context',
               'first_seen', 'last_seen', 'related_ttp', 'attack_id']
    rows.append(headers)

    type_to_context = {
        'ipv4':         ('network', 'high'),
        'domain':       ('network', 'high'),
        'url':          ('network', 'high'),
        'user_agent':   ('network', 'medium'),
        'registry':     ('host',    'high'),
        'file_windows': ('host',    'high'),
        'file_unix':    ('host',    'high'),
        'mutex':        ('host',    'high'),
        'pdb':          ('build',   'high'),
        'email':        ('contact', 'high'),
        'sha256':       ('file',    'high'),
        'sha1':         ('file',    'medium'),
        'md5':          ('file',    'medium'),
    }

    for cat, values in iocs.items():
        ctx, conf = type_to_context.get(cat, ('unknown', 'low'))
        for v in values:
            rows.append([cat, v, conf, ctx, '', '', '', ''])

    return rows


def write_csv(rows, output_path):
    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for row in rows:
            writer.writerow(row)


def render_stix(iocs, sample_info=None):
    """Render IOCs as a STIX 2.1 bundle."""
    bundle_id = f"bundle--{uuid.uuid4()}"
    objects = []

    # If sample_info has a SHA256, add an indicator for the file itself
    if sample_info and sample_info.get('sha256'):
        indicator_id = f"indicator--{uuid.uuid4()}"
        objects.append({
            "type": "indicator",
            "spec_version": "2.1",
            "id": indicator_id,
            "name": f"Malware sample {sample_info['sha256'][:16]}...",
            "pattern": f"[file:hashes.'SHA-256' = '{sample_info['sha256']}']",
            "pattern_type": "stix",
            "valid_from": datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
            "labels": ["malicious-activity"],
            "description": sample_info.get('description', 'Malware sample'),
        })

    # Add indicators for each IOC
    type_to_stix_pattern = {
        'ipv4':         lambda v: f"[ipv4-addr:value = '{v}']",
        'domain':       lambda v: f"[domain-name:value = '{v}']",
        'url':          lambda v: f"[url:value = '{v}']",
        'sha256':       lambda v: f"[file:hashes.'SHA-256' = '{v}']",
        'sha1':         lambda v: f"[file:hashes.'SHA-1' = '{v}']",
        'md5':          lambda v: f"[file:hashes.'MD5' = '{v}']",
        'email':        lambda v: f"[email-addr:value = '{v}']",
        'mutex':        lambda v: f"[mutex:name = '{v}']",
        'registry':     lambda v: f"[windows-registry-key:key = '{v}']",
        'file_windows': lambda v: f"[file:name = '{os.path.basename(v)}']",
        'file_unix':    lambda v: f"[file:name = '{os.path.basename(v)}']",
        'pdb':          lambda v: f"[file:name = '{os.path.basename(v)}']",
    }

    type_to_stix_label = {
        'ipv4':         'malicious-activity',
        'domain':       'malicious-activity',
        'url':          'malicious-activity',
        'sha256':       'malicious-activity',
        'sha1':         'malicious-activity',
        'md5':          'malicious-activity',
        'email':        'malicious-activity',
        'mutex':        'malicious-activity',
        'registry':     'malicious-activity',
        'file_windows': 'malicious-activity',
        'file_unix':    'malicious-activity',
        'pdb':          'malicious-activity',
    }

    for cat, values in iocs.items():
        if cat not in type_to_stix_pattern:
            continue
        for v in values:
            try:
                indicator_id = f"indicator--{uuid.uuid4()}"
                objects.append({
                    "type": "indicator",
                    "spec_version": "2.1",
                    "id": indicator_id,
                    "name": f"{cat}: {v[:60]}{'...' if len(v) > 60 else ''}",
                    "pattern": type_to_stix_pattern[cat](v),
                    "pattern_type": "stix",
                    "valid_from": datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
                    "labels": [type_to_stix_label[cat]],
                })
            except Exception as e:
                print(f"[!] Failed to create STIX indicator for {cat} {v}: {e}", file=__import__('sys').stderr)

    return {
        "type": "bundle",
        "id": bundle_id,
        "objects": objects,
    }


def write_stix(bundle, output_path):
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="Extract IOCs from text/Markdown analysis")
    parser.add_argument('input', help='Path to text/Markdown file to extract IOCs from')
    parser.add_argument('--output-csv', '-c', help='Output CSV path (default: iocs.csv in same dir)')
    parser.add_argument('--output-stix', '-s', help='Output STIX 2.1 JSON path')
    parser.add_argument('--print', action='store_true', help='Print extracted IOCs to stdout')
    parser.add_argument('--sample-sha256', help='Optional: sample SHA256 to include in STIX')
    parser.add_argument('--sample-description', help='Optional: sample description for STIX')
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"[!] Input file not found: {args.input}", file=__import__('sys').stderr)
        return 1

    with open(args.input, 'r', encoding='utf-8', errors='replace') as f:
        text = f.read()

    iocs = extract_iocs_from_text(text)

    total = sum(len(v) for v in iocs.values())
    print(f"[+] Extracted {total} IOCs:", file=__import__('sys').stderr)
    for cat, vals in iocs.items():
        if vals:
            print(f"    {cat}: {len(vals)}", file=__import__('sys').stderr)

    if args.print:
        print("\nExtracted IOCs:")
        print(json.dumps(iocs, indent=2))

    if args.output_csv or not (args.output_csv or args.output_stix or args.print):
        csv_path = args.output_csv or os.path.join(
            os.path.dirname(os.path.abspath(args.input)), 'iocs.csv'
        )
        rows = render_csv(iocs)
        write_csv(rows, csv_path)
        print(f"[+] CSV written to {csv_path}", file=__import__('sys').stderr)

    if args.output_stix:
        sample_info = {
            'sha256': args.sample_sha256,
            'description': args.sample_description or 'Malware sample (extracted IOCs)',
        }
        bundle = render_stix(iocs, sample_info)
        write_stix(bundle, args.output_stix)
        print(f"[+] STIX 2.1 bundle written to {args.output_stix}", file=__import__('sys').stderr)

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
