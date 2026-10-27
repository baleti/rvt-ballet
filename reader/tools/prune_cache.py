#!/usr/bin/env python3
"""Cap the size of a regenerable cache directory by deleting the least recently accessed files first.
    prune_cache.py [--dir ~/.cache/rvt-core] [--max-gb 8] [--dry-run]
Only regular files directly inside the directory are touched. Exit 0; prints what was freed."""
import argparse, os, sys


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--dir', default='~/.cache/rvt-core'); ap.add_argument('--max-gb', type=float, default=8.0)
    ap.add_argument('--dry-run', action='store_true'); a = ap.parse_args(argv)
    d = os.path.expanduser(a.dir)
    if not os.path.isdir(d): print('no such dir', d); return 0
    fs = []
    for n in os.listdir(d):
        p = os.path.join(d, n)
        try:
            st = os.lstat(p)
        except OSError: continue
        if os.path.isfile(p) and not os.path.islink(p): fs.append((st.st_atime, st.st_size, p))
    total = sum(f[1] for f in fs); cap = a.max_gb * 1e9; freed = n_del = 0
    for _, size, p in sorted(fs):
        if total - freed <= cap: break
        if not a.dry_run:
            try: os.remove(p)
            except OSError: continue
        freed += size; n_del += 1
    print('%s: %.2f GB in %d files, cap %.2f GB, %s %d files %.2f GB' % (d, total / 1e9, len(fs), a.max_gb, 'would delete' if a.dry_run else 'deleted', n_del, freed / 1e9))
    return 0


if __name__ == '__main__':
    sys.exit(main())
