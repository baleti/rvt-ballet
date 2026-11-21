#!/usr/bin/env python3
"""refresh_manifest_sha.py OUT_DIR : after rfa files were replaced on disk by a verified re-lift (staleness audit), bring manifest sha256/bytes
back in line. Only touches entries whose file is a readable OLE with BasicFileInfo; anything else is left and reported. Prints counts."""
import sys, os, json, hashlib, olefile, re
out = sys.argv[1]; mp = os.path.join(out, 'manifest.json')
m = json.load(open(mp)); upd = skip = 0
for f in m['families']:
    r = f.get('rfa')
    if not isinstance(r, dict) or r.get('status') != 'written' or not r.get('file'): continue
    p = r['file'] if os.path.isabs(r['file']) else os.path.join(out, r['file'])
    try:
        o = olefile.OleFileIO(p); ok = o.exists('BasicFileInfo') and not re.search(r'(?:[/\\]home[/\\]|[A-Za-z]:[/\\]|\w[/\\]\w)', o.openstream('BasicFileInfo').read().decode('utf-16le', 'replace')); o.close()
        b = open(p, 'rb').read()
    except Exception: ok = False
    if not ok: skip += 1; print('skipped', p); continue
    h = hashlib.sha256(b).hexdigest()
    if r.get('sha256') != h or r.get('bytes') != len(b): r['sha256'] = h; r['bytes'] = len(b); upd += 1
tmp = mp + '.tmp'; json.dump(m, open(tmp, 'w'), indent=1); os.replace(tmp, mp)
print('updated', upd, 'skipped', skip)
