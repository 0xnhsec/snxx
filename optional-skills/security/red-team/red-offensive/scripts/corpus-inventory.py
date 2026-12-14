#!/usr/bin/env python3
"""Inventory a source corpus: per-file hash table + per-directory summary.

Usage:
    python3 corpus-inventory.py /path/to/corpus [-o inventory.csv]

Emits CSV columns: dir,path,ext,bytes,sha256,zip,binary
  dir     first path segment when it looks like a topic id (NN, NNN), else 'root'
  zip     1 for .zip archives (contents NOT opened - ".zip" is not an audit)
  binary  1 for executable/asset extensions

Prints a per-dir table (files, MB, top extensions) and the duplicate-hash count.
Run this before citing any path or claiming coverage; re-run after the operator
reorganizes the tree and diff the dir column.
"""
import argparse
import collections
import csv
import hashlib
import os
import sys

BINARY_EXT = {
    '.exe', '.dll', '.sys', '.pdb', '.obj', '.o', '.lib', '.bin', '.so', '.elf',
    '.apk', '.png', '.jpg', '.jpeg', '.gif', '.ico', '.pdf', '.mp4', '.blf',
}


def sha256_file(path, max_bytes=64 * 1024 * 1024):
    size = os.path.getsize(path)
    if size > max_bytes:
        return ''
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def walk(root):
    rows = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != '.git']
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            parts = rel.split(os.sep)
            first = parts[0] if len(parts) > 1 else ''
            dirid = first if first.isdigit() else 'root'
            ext = os.path.splitext(name)[1].lower()
            try:
                size = os.path.getsize(full)
                digest = sha256_file(full)
            except OSError as exc:
                print(f'warn: {rel}: {exc}', file=sys.stderr)
                size, digest = -1, ''
            rows.append({
                'dir': dirid, 'path': rel, 'ext': ext, 'bytes': size,
                'sha256': digest, 'zip': int(ext == '.zip'),
                'binary': int(ext in BINARY_EXT),
            })
    rows.sort(key=lambda r: (r['dir'], r['path']))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('-o', '--out', default='corpus-inventory.csv')
    args = ap.parse_args()

    rows = walk(args.root)
    with open(args.out, 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=['dir', 'path', 'ext', 'bytes', 'sha256', 'zip', 'binary'])
        writer.writeheader()
        writer.writerows(rows)

    stats = collections.defaultdict(lambda: [0, 0, collections.Counter()])
    for r in rows:
        s = stats[r['dir']]
        s[0] += 1
        s[1] += max(r['bytes'], 0)
        s[2][r['ext'] or '(none)'] += 1

    print(f"{'dir':6} {'files':>5} {'MB':>8}  top extensions")
    for d in sorted(stats):
        n, size, exts = stats[d]
        top = ', '.join(f'{k}:{v}' for k, v in exts.most_common(5))
        print(f'{d:6} {n:5d} {size / 1e6:8.2f}  {top}')

    seen = collections.Counter(r['sha256'] for r in rows if r['sha256'])
    groups = [c for c in seen.values() if c > 1]
    print(f'\nrows={len(rows)}  dirs={len(stats)}  size_MB={sum(r["bytes"] for r in rows if r["bytes"] > 0) / 1e6:.1f}')
    print(f'zips={sum(r["zip"] for r in rows)}  dup_groups={len(groups)}  dup_files={sum(groups)}  out={args.out}')


if __name__ == '__main__':
    main()
