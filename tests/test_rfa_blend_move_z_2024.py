"""regression (c6x-opusfams 2026-11-26, 5. Families 'edit family sweep/blend', Revit 2024): vertical blend move tools/rfa_move_blend_z.py.
Revit-made synthetic pairs (Generic Model template, one rectangular Blend 2917, BottomOffset 0.4 -> 2.0 and TopOffset 1.7 -> 3.3 set by the Revit 2024 API;
local files ~/scratch-c6xof/fx/fm2024_p{1,2}_{a,b}.rfa, skipped when absent):
  p2 (top centred over base): our Z item (with stamp), element header and R record are byte-equal to Revit's;
  p1 (off-centre top): header and R record byte-equal; Z item differs only in the 6 derived lengths + 2 normal components Revit recomputes to 1 ulp
     (measured offsets 1103 1281 1289 1313 1321 1426 2598 2631 in the body) and in the stamp.
Refusals (rc 2, no output written): a depth change (non-rigid), a non-blend element, the unchanged offsets, an existing output."""
import os, sys, struct, tempfile, shutil
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_move_blend_z as T
FX = os.path.expanduser('~/scratch-c6xof/fx'); EID = 2917
P = {k: (os.path.join(FX, 'fm2024_%s_a.rfa' % k), os.path.join(FX, 'fm2024_%s_b.rfa' % k)) for k in ('p1', 'p2')}
if not all(os.path.exists(x) for ab in P.values() for x in ab): print('skip'); sys.exit(0)
P1_DERIVED = {1103, 1281, 1289, 1313, 1321, 1426, 2598, 2631}


def parts(p):
    s = SE.Session(p); W = s.ctx.W; t = s.template(EID); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
    i, r, log, q = s.trace(EID); return s.J.get(zk + W, 4), s.J.get(zk + W + 8, L), t['hdr'], s.J.get(i, q - i)


td = tempfile.mkdtemp(); fails = 0
try:
    for k, (a, b) in P.items():
        out = os.path.join(td, k + '.rfa'); before = open(a, 'rb').read()
        rc = T.main([a, out, str(EID), '2.0', '3.3'])
        assert open(a, 'rb').read() == before, 'source modified'
        if rc != 0: print('FAIL', k, 'rc', rc); fails += 1; continue
        so, zo, ho, ro = parts(out); sr, zr, hr, rr = parts(b)
        if ho != hr or ro != rr: print('FAIL', k, 'header/R differ from Revit'); fails += 1; continue
        dz = [o for o in range(len(zo)) if zo[o] != zr[o]] if len(zo) == len(zr) else None
        if k == 'p2':
            ok = zo == zr and so == sr
        else:
            ok = bool(dz) and all(any(d <= o < d + 8 for d in P1_DERIVED) for o in dz)
        print('PASS' if ok else 'FAIL', k, 'Z diff bytes vs Revit', len(dz) if dz is not None else 'len')
        fails += not ok
    a = P['p2'][0]
    for args, why in (([a, os.path.join(td, 'r1.rfa'), str(EID), '2.0', '3.5'], 'depth change'), ([a, os.path.join(td, 'r2.rfa'), '1', '2.0', '3.3'], 'non-blend id'),
                      ([a, os.path.join(td, 'r3.rfa'), str(EID), '0.4', '1.7'], 'no-op'), ([a, a, str(EID), '2.0', '3.3'], 'existing output')):
        before = open(a, 'rb').read(); rc = T.main(args)
        ok = rc == 2 and (args[1] == a or not os.path.exists(args[1])) and open(a, 'rb').read() == before
        print('PASS' if ok else 'FAIL', 'refusal', why); fails += not ok
finally:
    shutil.rmtree(td, ignore_errors=True)
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
