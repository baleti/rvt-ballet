#!/usr/bin/env python3
"""rvt_memswap.py BASE.rvt OUT.rvt PARTITION BASE_FIRST N_BASE DONOR.rvt DONOR_FIRST N_DONOR: ddmin helper. Replaces N_BASE consecutive members of BASE's partition by N_DONOR (>= N_BASE) members of DONOR
(raw content plus the donor's own frame X1/X2), leaving every other member as stored. Used to test whether a RE-CUT of member boundaries (same bytes, other cut points) or an insertion is what Revit rejects.
Pad/ECC/frames through write-lab wledit/wlpart. Autodesk samples / synthetic only."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab')
sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import wledit
from rvtballet import segedit as S
base, dst, pn, b0, nb, donor, d0, nd = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], int(sys.argv[7]), int(sys.argv[8])
assert nd >= nb
D = S.SegPart(donor, pn)
def fr(j):
    o = 24 if j == 0 else 12; fb = D.frame_before(j)[1]; return struct.unpack_from('<I', fb, o)[0], struct.unpack_from('<I', fb, o + 8)[0]
ed = wledit.Editor(base); pt = ed.part(pn)
for _ in range(nd - nb): pt.add_member_after(b0 + nb - 1)
for i in range(nd):
    m = pt.mem[b0 + i]; m['raw'] = bytearray(D.member_raw(d0 + i)); m['dirty'] = True; x1, x2 = fr(d0 + i); m['x1set'] = x1; m['x2'] = x2
print('swapped base %d..%d (%d) <- donor %d..%d (%d)' % (b0, b0 + nb - 1, nb, d0, d0 + nd - 1, nd), 'joined same:', b''.join(bytes(pt.mem[b0 + i]['raw']) for i in range(nd)) == b''.join(S.SegPart(base, pn).member_raw(b0 + i) for i in range(nb)))
ed.save(dst)
