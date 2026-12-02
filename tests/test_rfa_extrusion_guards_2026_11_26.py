"""regression (c6x-opusfams 2026-11-26, item 35): two rfa_set_extrusion_end false accepts found with Revit-made twins of real family edits (judge1 could not see them).
(1) value matching on a Z item size without a Revit-made pair: a real 2022 family (W=4, 3852-byte Z item) held one more double equal to the old end that Revit's own edit
    leaves unchanged; the old size range 2000..12000 admitted it. Unit check on a crafted body (no file needed): fails before 11f6d35, passes after.
(2) an extrusion associated with a family parameter (ParamIdPair in its R record): Revit keeps the end driven by the family parameter. Revit-made synthetic family
    ~/scratch-c6xof/fx/fe2024_assoc_a.rfa (Extrusion End associated with 'ExtH'; skipped when absent): must be refused, nothing written.
Positive control: Revit-made L-profile pair fe2024_lshape_{a,b}.rfa (6 edges, 4254-byte Z item, a measured size): our result is byte-identical to Revit's (skipped when absent)."""
import os, sys, struct, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as T
FX = os.path.expanduser('~/scratch-c6xof/fx')
fails = 0

# (1) crafted 3852-byte W=4 body: end 0.5387 at the 4-byte-id end slots 68/116 plus 8 more matching doubles
b = bytearray(3852); E, S = 0.538707, -0.038707
for o in (68, 116, 500, 600, 700, 800, 900, 1000, 3129): struct.pack_into('<d', b, o, E)
try: T.patch_body_generic(bytes(b), E + 0.5, S, W=4); ok = False
except SE.Refused: ok = True
print('PASS' if ok else 'FAIL', 'unmeasured 3852-byte Z item refused'); fails += not ok


def zbody(p, eid=2916):
    s = SE.Session(p); W = s.ctx.W; t = s.template(eid); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
    return s.J.get(zk + W + 8, L)


with tempfile.TemporaryDirectory() as td:
    f = os.path.join(FX, 'fe2024_assoc_a.rfa')
    if os.path.exists(f):
        before = open(f, 'rb').read(); out = os.path.join(td, 'assoc.rfa'); rc = T.main([f, out, '2916', '3.3'])
        ok = rc == 2 and not os.path.exists(out) and open(f, 'rb').read() == before
        print('PASS' if ok else 'FAIL', 'associated extrusion refused'); fails += not ok
    else: print('skip associated extrusion (fixture absent)')
    MA = os.path.expanduser('~/scratch-c6xof/ma/')      # item 64: Material associated to family parameter Mat (non-geometric): Revit's end edit ma_b
    if os.path.exists(MA + 'ma_a.rfa') and os.path.exists(MA + 'ma_b.rfa'):
        def recs(p):
            s_ = SE.Session(p); o_ = {}
            for e_ in sorted(s_.known_ids()):
                try: i_, r_, l_, q_ = s_.trace(e_); o_[e_] = s_.J.get(i_ + 4, q_ - i_ - 4)
                except Exception: o_[e_] = None
            return o_
        out = os.path.join(td, 'ma.rfa'); rc = T.main([MA + 'ma_a.rfa', out, '2916', '1.8'])
        ok = rc == 0 and recs(out) == recs(MA + 'ma_b.rfa')
        print('PASS' if ok else 'FAIL', 'material-associated extrusion: end edit equals Revit twin for every record'); fails += not ok
        for y, e in (('2020', 7432), ('2021', 7497), ('2022', 7562), ('2023', 7651), ('2025', 7672), ('2026', 7681)):
            a_, b_ = MA + 'my%s_a.rfa' % y, MA + 'my%s_b.rfa' % y
            if not (os.path.exists(a_) and os.path.exists(b_)): continue
            out = os.path.join(td, 'my%s.rfa' % y); rc = T.main([a_, out, str(e), '1.8'])
            ok = rc == 0 and recs(out) == recs(b_)
            print('PASS' if ok else 'FAIL', '%s material-associated extrusion: end edit equals Revit twin' % y); fails += not ok
    a, bb = os.path.join(FX, 'fe2024_lshape_a.rfa'), os.path.join(FX, 'fe2024_lshape_b.rfa')
    if os.path.exists(a) and os.path.exists(bb):
        out = os.path.join(td, 'l.rfa'); rc = T.main([a, out, '2916', '3.3'])
        ok = rc == 0 and zbody(out) == zbody(bb)
        print('PASS' if ok else 'FAIL', 'L-profile byte-identical to Revit'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
