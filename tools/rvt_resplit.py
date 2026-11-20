#!/usr/bin/env python3
"""rvt_resplit.py IN.rvt OUT.rvt PARTITION MEMBER REF.rvt REFMEMBER [CUT]: lab tool for the single-variable test of the member-size cap.
Splits ONE oversize member of IN (MEMBER of PARTITION) into two members at CUT bytes (default 131088, Revit's own cut: a record longer than a member is cut mid-record) and gives them the
frame fields (X1, X2) that REF.rvt (an unmerged sibling, e.g. the original) has for REFMEMBER and REFMEMBER+1. Every other member keeps its stored bytes. Uses write-lab wlpart/wledit for the member
insert, frames, page ECC and pad handling. Autodesk samples / synthetic only; validate with tools/rvt_memcap.py, write-lab/vcheck.py, then judge in the Revit VM."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab')
sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import wledit
from rvtballet import segedit as S
src, dst, pn, k, ref, rk = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], int(sys.argv[6]); cut = int(sys.argv[7]) if len(sys.argv) > 7 else 131088
R = S.SegPart(ref, pn)
def fr(j):
    o = 24 if j == 0 else 12; fb = R.frame_before(j)[1]; return struct.unpack_from('<I', fb, o)[0], struct.unpack_from('<I', fb, o + 8)[0]
(x1a, x2a), (x1b, x2b) = fr(rk), fr(rk + 1)
f1 = lambda j: struct.unpack_from('<I', R.frame_before(j)[1], 8)[0] if j else None      # piece code of the frame in front of the member (4 ordinary, 6/7/5 first/middle/last piece of a mid-record cut); Revit rejects wrong codes (c5x-opusdiag 2026-11-20)
ed = wledit.Editor(src); pt = ed.part(pn); m = pt.mem[k]; raw = bytes(m['raw'])
assert len(raw) == len(R.member_raw(rk)) + len(R.member_raw(rk + 1)) and raw == R.member_raw(rk) + R.member_raw(rk + 1), 'member %d is not the concatenation of ref members %d and %d' % (k, rk, rk + 1)
la = len(R.member_raw(rk))
x2a += cut - la; x2b -= cut - la      # X2 = member length minus a constant per frame: follow the moved cut
pt.add_member_after(k)
m['raw'] = bytearray(raw[:cut]); m['dirty'] = True; m['x1set'] = x1a; m['x2'] = x2a
if f1(rk) is not None: m['f1'] = f1(rk)
n = pt.mem[k + 1]; n['raw'] = bytearray(raw[cut:]); n['dirty'] = True; n['x1set'] = x1b; n['x2'] = x2b; n['f1'] = f1(rk + 1)
print('split member', k, len(raw), '->', cut, len(raw) - cut, 'frames x1/x2', (x1a, x2a), (x1b, x2b))
ed.save(dst)
