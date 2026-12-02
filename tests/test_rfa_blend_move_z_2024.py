"""regression (c6x-opusfams 2026-11-26, 5. Families 'edit family sweep/blend', Revit 2024): vertical blend move tools/rfa_move_blend_z.py.
Revit-made synthetic pairs (Generic Model template, one rectangular Blend 2917, BottomOffset 0.4 -> 2.0 and TopOffset 1.7 -> 3.3 set by the Revit 2024 API;
local files ~/scratch-c6xof/fx/fm2024_p{1,2}_{a,b}.rfa, skipped when absent):
  p2 (top centred over base): our Z item (with stamp), element header and R record are byte-equal to Revit's;
  p1 (off-centre top): header and R record byte-equal; Z item differs only in the 6 derived lengths + 2 normal components Revit recomputes to 1 ulp
     (2024: offsets 1103 1281 1289 1313 1321 1426 2598 2631 in the body; every year: each differing byte lies in a double within 1e-12 of Revit's) and in the stamp.
Refusals (rc 2, no output written): a depth change (non-rigid), a non-blend element, the unchanged offsets, an existing output."""
import os, sys, struct, tempfile, shutil
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_move_blend_z as T
FX = os.path.expanduser('~/scratch-c6xof/fx')
EIDS = {'2020': 7429, '2021': 2750, '2022': 2815, '2023': 2906, '2024': 2917, '2025': 2928, '2026': 2939}      # the blend of each Revit-made pair
P = {(y, k): (os.path.join(FX, 'fm%s_%s_a.rfa' % (y, k)), os.path.join(FX, 'fm%s_%s_b.rfa' % (y, k))) for y in EIDS for k in ('p1', 'p2')}
P = {yk: ab for yk, ab in P.items() if all(os.path.exists(x) for x in ab)}
if ('2024', 'p2') not in P: print('skip'); sys.exit(0)
P1_DERIVED = {1103, 1281, 1289, 1313, 1321, 1426, 2598, 2631}


def parts(p, EID):
    s = SE.Session(p); W = s.ctx.W; t = s.template(EID); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
    i, r, log, q = s.trace(EID); return s.J.get(zk + W, 4), s.J.get(zk + W + 8, L), t['hdr'], s.J.get(i, q - i)


td = tempfile.mkdtemp(); fails = 0
try:
    for (y, k), (a, b) in sorted(P.items()):
        EID = EIDS[y]; out = os.path.join(td, y + k + '.rfa'); before = open(a, 'rb').read()
        rc = T.main([a, out, str(EID), '2.0', '3.3'])
        assert open(a, 'rb').read() == before, 'source modified'
        if rc != 0: print('FAIL', k, 'rc', rc); fails += 1; continue
        so, zo, ho, ro = parts(out, EID); sr, zr, hr, rr = parts(b, EID)
        if ho != hr or ro != rr: print('FAIL', k, 'header/R differ from Revit'); fails += 1; continue
        dz = [o for o in range(len(zo)) if zo[o] != zr[o]] if len(zo) == len(zr) else None
        if k == 'p2':
            ok = zo == zr and so == sr
        else:
            def tiny(o):      # o lies inside a double that differs from Revit's by at most ~1 ulp (derived value Revit recomputes)
                for d0 in range(max(0, o - 7), min(o, len(zo) - 8) + 1):
                    u, v = struct.unpack_from('<d', zo, d0)[0], struct.unpack_from('<d', zr, d0)[0]
                    if u != v and abs(u - v) <= 1e-12 * max(1.0, abs(v)): return True
                return False
            ok = bool(dz) and all(tiny(o) for o in dz) and (y != '2024' or all(any(d <= o < d + 8 for d in P1_DERIVED) for o in dz))
        print('PASS' if ok else 'FAIL', y, k, 'Z diff bytes vs Revit', len(dz) if dz is not None else 'len')
        fails += not ok
    # bottom 0.0 rectangle (Revit default bottom; Revit-made z0 pair: Bottom 0.0 -> 1.6, Top 1.3 -> 2.9): header and R byte-equal, Z only ulp-level derived values
    for y in sorted(EIDS):
      z0a, z0b = os.path.join(FX, 'fq%s_z0_a.rfa' % y), os.path.join(FX, 'fq%s_z0_b.rfa' % y)
      if os.path.exists(z0a) and os.path.exists(z0b):
        out = os.path.join(td, 'z0%s.rfa' % y); rc = T.main([z0a, out, str(EIDS[y]), '1.6', '2.9']); ok = rc == 0
        if ok:
            so, zo, ho, ro = parts(out, EIDS[y]); sr, zr, hr, rr = parts(z0b, EIDS[y]); dz = [o for o in range(len(zo)) if zo[o] != zr[o]]
            ok = ho == hr and ro == rr and all(any(struct.unpack_from('<d', zo, d0)[0] != struct.unpack_from('<d', zr, d0)[0] and abs(struct.unpack_from('<d', zo, d0)[0] - struct.unpack_from('<d', zr, d0)[0]) <= 1e-12 * max(1.0, abs(struct.unpack_from('<d', zr, d0)[0])) for d0 in range(max(0, o - 7), min(o, len(zo) - 8) + 1)) for o in dz)
        print('PASS' if ok else 'FAIL', y, 'z0 (bottom 0.0)'); fails += not ok
    # 2026-12-02 (OPUS-FAMS 40): the flag byte is the Z state byte (zstate_model). Every Revit 2024 pair fq2024_<k> whose target the model defines is now accepted
    # and must equal Revit's own file (header, R record and Z item; doubles within 4 ulp), with targets = Revit's R-record values. Before 2026-12-02 neg/neg2/dn/n06/n07/
    # ups/b12/upeq were refused (tool wrote a constant 0x08); cell-edge targets (b135, b13d2: centre exactly 2.0) stay refused.
    def ulpeq(x, y):
        return len(x) == len(y) and all(any(j >= 0 and j + 8 <= len(x) and 0 < abs(struct.unpack_from('<q', x, j)[0] - struct.unpack_from('<q', y, j)[0]) <= 4 for j in range(i - 7, i + 1)) for i in range(len(x)) if x[i] != y[i])
    for k, accept in (('b12', 1), ('dn', 1), ('n06', 1), ('n07', 1), ('neg', 1), ('neg2', 1), ('ups', 1), ('upeq', 1), ('b135', 0), ('b13d2', 0)):
        fa, fb = os.path.join(FX, 'fq2024_%s_a.rfa' % k), os.path.join(FX, 'fq2024_%s_b.rfa' % k)
        if not (os.path.exists(fa) and os.path.exists(fb)): continue
        sr, zr, hr, rr = parts(fb, 2917); s0 = SE.Session(fb); W0 = s0.ctx.W; i0 = s0.trace(2917)[0]
        nb, nt = sorted(struct.unpack_from('<d', rr, o)[0] for o in T.LAYOUTS[W0]['rpv'])
        before = open(fa, 'rb').read(); o2 = os.path.join(td, 'tw' + k + '.rfa'); rc = T.main([fa, o2, '2917', repr(nb), repr(nt)])
        if accept:
            ok = rc == 0 and open(fa, 'rb').read() == before
            if ok: so, zo, ho, ro = parts(o2, 2917); ok = ulpeq(zo, zr) and ulpeq(ho, hr) and ulpeq(ro, rr)
            print('PASS' if ok else 'FAIL', '2024', k, 'accepted, equals Revit twin'); fails += not ok
        else:
            ok = rc == 2 and not os.path.exists(o2) and open(fa, 'rb').read() == before
            print('PASS' if ok else 'FAIL', '2024', k, 'refused (centre on a cell edge)'); fails += not ok
    # item 32: bottom 0.0 -> 1.35 (depth 1.3) passed the e648b5a guard, but Revit's own state 1.35/2.65 (pair fq2024_b135) has flag 0x00, not the 0x08 the tool writes: refused
    f = os.path.join(FX, 'fq2024_z0_a.rfa'); fb = os.path.join(FX, 'fq2024_b135_b.rfa')
    if os.path.exists(f) and os.path.exists(fb):
        before = open(f, 'rb').read(); o2 = os.path.join(td, 'b135.rfa'); rc = T.main([f, o2, '2917', '1.35', '2.65'])
        ok = rc == 2 and not os.path.exists(o2) and open(f, 'rb').read() == before
        print('PASS' if ok else 'FAIL', '2024 z0 -> 1.35 refused (Revit flag 0x00 there)'); fails += not ok
    # hexagon / circle profiles: Revit also changes non-ulp data there (a small integer, a -2 -> 0 value): must stay refused
    for k in ('hx', 'ci'):
        f = os.path.join(FX, 'fq2024_%s_a.rfa' % k)
        if os.path.exists(f):
            before = open(f, 'rb').read(); o2 = os.path.join(td, k + '.rfa'); rc = T.main([f, o2, '2917', '2.0', '3.3'])
            ok = rc == 2 and not os.path.exists(o2) and open(f, 'rb').read() == before
            print('PASS' if ok else 'FAIL', 'refusal', k, 'profile'); fails += not ok
    a = P[('2024', 'p2')][0]; EID = EIDS['2024']
    for args, why in (([a, os.path.join(td, 'r1.rfa'), str(EID), '2.0', '3.5'], 'depth change'), ([a, os.path.join(td, 'r2.rfa'), '1', '2.0', '3.3'], 'non-blend id'),
                      ([a, os.path.join(td, 'r3.rfa'), str(EID), '0.4', '1.7'], 'no-op'), ([a, a, str(EID), '2.0', '3.3'], 'existing output')):
        before = open(a, 'rb').read(); rc = T.main(args)
        ok = rc == 2 and (args[1] == a or not os.path.exists(args[1])) and open(a, 'rb').read() == before
        print('PASS' if ok else 'FAIL', 'refusal', why); fails += not ok
    o22 = os.path.expanduser('~/rvt-samples/rac_basic_sample_family-2019.rfa')
    if os.path.exists(o22) and '2019' not in T.YEARS:
        before = open(o22, 'rb').read(); rc = T.main([o22, os.path.join(td, 'r22.rfa'), '1', '2.0', '3.3'])
        ok = rc == 2 and not os.path.exists(os.path.join(td, 'r22.rfa')) and open(o22, 'rb').read() == before
        print('PASS' if ok else 'FAIL', 'refusal unmeasured year 2019 (Autodesk sample)'); fails += not ok
finally:
    shutil.rmtree(td, ignore_errors=True)
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
