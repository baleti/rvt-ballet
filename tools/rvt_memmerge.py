#!/usr/bin/env python3
"""rvt_memmerge.py BASE.rvt OUT.rvt PARTITION K FRAMEREF.rvt FRAMEREFMEMBER: negative control for the member-size theory. Merges members K and K+1 of BASE into ONE member (concatenated content), dropping the frame between
them; the merged member's frame X1/X2 are copied from FRAMEREF's member FRAMEREFMEMBER (e.g. the corrupt add_fp.rvt member 62, which is the same merge). Everything else stays as stored.
BASE should be a file that opens in Revit, so that a rejection is caused by the merge alone. Autodesk samples / synthetic only."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab')
sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import wledit
from rvtballet import segedit as S
base, dst, pn, k, ref, rk = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], int(sys.argv[6])
R = S.SegPart(ref, pn); o = 24 if rk == 0 else 12; fb = R.frame_before(rk)[1]; x1 = struct.unpack_from('<I', fb, o)[0]; x2 = struct.unpack_from('<I', fb, o + 8)[0]
ed = wledit.Editor(base); pt = ed.part(pn); pt.LIMIT = 10 ** 9; a, b = pt.mem[k], pt.mem[k + 1]      # negative control: bypass the wlpart cap guard on purpose
a['raw'] = bytearray(bytes(a['raw']) + bytes(b['raw'])); a['dirty'] = True; a['x1set'] = x1; a['x2'] = x2
del pt.mem[k + 1]; del pt.gaps[k]; pt.n -= 1       # the frame after the merged member is the one that followed member k+1
print('merged members', k, k + 1, '->', len(a['raw']), 'frame x1/x2', x1, x2, 'members now', pt.n)
ed.save(dst)
