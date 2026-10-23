"""curtain_probe.py FILE VIEWID : curtain mullions / panels (-2000171 / -2000170) and curtain walls the view lists, drawn vs no prim, with bbox and info keys."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.decode import Decoder
from rvtsheets.visibility import Visibility
from rvtsheets.viewdraw import ViewDrawer
dec = Decoder(sys.argv[1]); doc = dec.doc(); vis = Visibility(dec, doc); vid = int(sys.argv[2])
dr = ViewDrawer(dec, doc).draw(vid)
drawn = collections.Counter(p.get('elem') for p in dr['prims'])
n = 0
for i in vis.elements(vid):
    e = vis.info.info.get(i, {})
    bb0 = vis.info.bbox(i)
    if len(sys.argv) > 3 and sys.argv[3] == "area" and bb0 is not None and bb0[1][0] > 50 and bb0[1][1] > -54 and bb0[0][1] < -44 and bb0[0][2] < 4 or len(sys.argv) <= 3 and (e.get('cat') in (-2000171, -2000170) or e.get('cls') in ('CurtainGridLine', 'CurtainWall', 'CurtainSystem')):
        if n == 0: print('keys', sorted(e))
        n += 1
        bb = vis.info.bbox(i); bb = None if bb is None else [v for r in bb for v in r]
        print(i, e.get('cls'), e.get('type'), e.get('cat'), 'drawn', drawn.get(i, 0), 'bbox', [round(x, 1) for x in bb] if bb else None, 'host', e.get('host'))
