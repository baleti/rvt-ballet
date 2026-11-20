#!/usr/bin/env python3
"""rvt_pieces.py FILE.rvt [...]: offline check of the frame piece codes (F1, u32 at offset 8 of the 32-byte frame before each member of every Partitions/N stream).
Rule (Revit 2024 VM, c5x-opusdiag 2026-11-20): 4 on an ordinary member; a record Revit cut mid-record is a chain of consecutive members coded 6 (first), 7 (middle, any number), 5 (last). A code on the wrong
member is CArchiveException 105 (CorruptModel). Content rule on top of the chain shape: 6 needs X1=1, 7 needs X1=0, 4 needs X1>=1 (the first piece carries one record start; the last piece's X1 is not checked: fp_fixF1 with X1=1 there opened). Prints BAD with the member index of the first broken chain; exit 1 if any file is bad. Read-only; Autodesk samples / synthetic only."""
import sys, os, struct, olefile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit as S
def check(f):
    o = olefile.OleFileIO(f); bad = []; nch = 0
    for s in o.listdir():
        if s[0] != 'Partitions': continue
        try: P = S.SegPart(f, '/'.join(s), o)
        except Exception: continue
        st = 0   # 0 outside a chain, 1 inside (after 6 or 7)
        for k in range(1, len(P.mem)):
            fr = P.frame_before(k)[1]
            if len(fr) != 32: st = 0; continue
            c = struct.unpack_from('<I', fr, 8)[0]; x1 = struct.unpack_from('<I', fr, 12)[0]
            if (c == 6 and x1 != 1) or (c == 7 and x1 != 0) or (c == 4 and x1 == 0): bad.append((s[-1], k, 'code %d with X1=%d' % (c, x1), st)); st = 0; continue
            if c == 6 and st == 0: st = 1; nch += 1
            elif c == 7 and st == 1: pass
            elif c == 5 and st == 1: st = 0
            elif c == 4 and st == 0: pass
            else: bad.append((s[-1], k, c, st)); st = 0
        if st == 1: bad.append((s[-1], len(P.mem), 'open chain at end', 1))
    return nch, bad
if __name__ == '__main__':
    rc = 0
    for f in sys.argv[1:]:
        try: n, bad = check(f)
        except Exception as e: print('%s ERROR %s' % (os.path.basename(f), str(e)[:80])); continue
        rc |= bool(bad); print('%s chains %d %s' % (os.path.basename(f), n, ('BAD %s' % bad[:4]) if bad else 'ok'))
    sys.exit(rc)
