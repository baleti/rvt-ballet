#!/usr/bin/env python3
"""manifest_mode.py DIR... : classify rvt-extract output folders from their manifest.json (aggregate counts only).
pre-fix   : no top-level 'mode' key (written before 2026-12-02; if it was a --low-memory run its family types are unverified, see README)
low-memory: mode.low_memory true (equal to the normal lift on the Autodesk samples 2017-2026, see README)
normal    : mode.low_memory false
Searches each DIR for manifest.json files (any depth). Prints one count line per class; --list prints the folder per class too (local paths only, do not quote client names)."""
import sys, os, json, collections
args = [a for a in sys.argv[1:] if a != '--list']; lst = '--list' in sys.argv
if not args: sys.exit(__doc__)
c = collections.Counter(); where = collections.defaultdict(list); bad = 0
for d in args:
    for root, _dirs, files in os.walk(d):
        if 'manifest.json' not in files or os.path.basename(root) == 'families' and 'manifest.json' in files and os.path.exists(os.path.join(os.path.dirname(root), 'manifest.json')): continue
        try: m = json.load(open(os.path.join(root, 'manifest.json')))
        except Exception: bad += 1; continue
        if not isinstance(m, dict): continue
        k = 'pre-fix' if 'mode' not in m else ('low-memory' if m['mode'].get('low_memory') else 'normal')
        c[k] += 1; where[k].append(root)
print(dict(c), 'unreadable', bad)
if lst:
    for k, v in where.items():
        for r in v: print(k, r)
