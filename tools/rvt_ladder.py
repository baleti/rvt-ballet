#!/usr/bin/env python3
"""rvt_ladder.py SRC.rvt OUTDIR : build the mutation-ladder rungs (c6x-corruptdiag, 2026-11-20) for ONE unedited Autodesk sample, to be judged in the offline Revit VM.
Rungs built here with rvtballet.segedit (single-partition files): L0 byte copy; L2f / L2s recompress one member with its content unchanged (fit = same compressed length,
shift = free length); L3f / L3s change one byte (same length) inside the first UTF-16 'Level' name string, fit / shift layout. Prints one TSV line per rung (name, sha8).
Higher rungs (L4 grow, L5-L8 stamp/page/idlist/ElemTable) need raw stream patches and are added separately. Autodesk samples / synthetic only."""
import os, sys, shutil, hashlib
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, '..'))
from rvtballet import segedit as S
src, od = sys.argv[1], sys.argv[2]; os.makedirs(od, exist_ok=True)
sha8 = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8]
def emit(n, p): print('%s\t%s\t%s' % (n, p, sha8(p)), flush=True)
p0 = os.path.join(od, 'L0.rvt'); shutil.copyfile(src, p0); emit('L0', p0)
for mode in ('fit', 'shift'):
    s = S.Session(src); k = len(s.sp.mem) // 2; s.touch(s.sp.offs[k], 1)
    d = os.path.join(od, 'L2%s.rvt' % mode[0])
    if os.path.exists(d): os.remove(d)
    try: s.write(d, mode=mode); emit('L2' + mode[0], d)
    except S.Refused as e: print('L2%s\tREFUSED\t%s' % (mode[0], str(e)[:160]))
    except IndexError: print('L2%s\tNOOP\t(fit keeps unchanged members byte for byte: identical to L0, no file)' % mode[0])
pat = 'Level'.encode('utf-16-le')
for mode in ('fit', 'shift'):
    s = S.Session(src); off = None
    for k in range(len(s.sp.mem)):
        i = s.J.raw(k).find(pat)
        if i >= 0: off = s.sp.offs[k] + i + 8; break      # 'l' of Level: 'Level' -> 'Levex'
    if off is None: sys.exit('no Level string found')
    s._replace(off, 2, 'x'.encode('utf-16-le'), 'ladder L3')
    d = os.path.join(od, 'L3%s.rvt' % mode[0])
    if os.path.exists(d): os.remove(d)
    try: s.write(d, mode=mode); emit('L3' + mode[0], d)
    except S.Refused as e: print('L3%s\tREFUSED\t%s' % (mode[0], str(e)[:160]))
# L4x: grow the same string by one character WITHOUT fixing the record length (negative control: expected to be rejected; the fixed-length L4 needs an element-level edit)
s = S.Session(src); off = None
for k in range(len(s.sp.mem)):
    i = s.J.raw(k).find(pat)
    if i >= 0: off = s.sp.offs[k] + i + 8; break
s._replace(off, 2, 'xy'.encode('utf-16-le'), 'ladder L4x')
d = os.path.join(od, 'L4x.rvt')
if os.path.exists(d): os.remove(d)
try: s.write(d, mode='shift'); emit('L4x', d)
except S.Refused as e: print('L4x\tREFUSED\t%s' % str(e)[:160])
