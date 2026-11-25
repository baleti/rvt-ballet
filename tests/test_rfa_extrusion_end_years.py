"""regression (c6x-opusfams, 5. Families 'edit family extrusion/void' 2021-2023): on 4-byte-id files the extrusion end slots sit at Z offset 68/116, not 72/120,
and the year gate admitted 2024 only. Revit-made synthetic a/b pairs (Generic Model template, EndOffset 1.7 -> 3.3 made by the Revit API; local files under
~/scratch-c6xof/fx, skipped when absent): our Z item must be byte-equal to Revit's own for every pair. 2020 (2026-11-25): the 2020 guest has no family templates, so its pair is an extrusion added by the
Revit 2020 API to the Autodesk racbasicsamplefamily-2020.rfa (new extrusion 7428); same 31-slot layout as 2021."""
import os, sys, struct, tempfile, glob
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
FX = os.path.expanduser('~/scratch-c6xof/fx')
pairs = [(a, a.replace('_a.rfa', '_b.rfa')) for a in sorted(glob.glob(os.path.join(FX, 'fx202[0-3]_*_a.rfa')))]
if not pairs: print('skip'); sys.exit(0)
def z(p, eid):
    s = SE.Session(p); W = s.ctx.W; t = s.template(eid); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; return s.J.get(zk + W + 8, L)
def ext(p):
    s = SE.Session(p); return next(e for e in s.ids() if s.template(e)['cls'] == 'ExtrusionElem') if hasattr(s, 'ids') else None
td = tempfile.mkdtemp()
for a, b in pairs:
    eid = {'2020': 7428, '2021': 2749, '2022': 2814, '2023': 2905}[os.path.basename(a)[2:6]]
    out = os.path.join(td, os.path.basename(a))
    rc = T.main([a, out, str(eid), '3.3'])
    if rc != 0: print('FAIL refused', os.path.basename(a)); sys.exit(1)
    if z(out, eid) != z(b, eid): print('FAIL Z item differs from Revit-made', os.path.basename(a)); sys.exit(1)
    print('ok', os.path.basename(a))
print('rfa extrusion end 2020-2023 OK')
