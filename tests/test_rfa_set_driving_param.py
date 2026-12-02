"""rfa_set_driving_param (c6x-opusfams 2026-12-02, item 44): changing the family parameter that drives an extrusion's end offset equals Revit's own
FamilyManager.Set result byte for byte (Revit 2024 twins ~/scratch-c6xof/pd/pd_{0,1,2}.rfa = fe2024_assoc_a with ExtH 2.5 / 3.0 / 4.0; Z item, element
header, R record, Family record; the 4.0 case also changes the Z state byte 0x00 -> 0x08). Refuses an extrusion without a driving parameter.
Revit-made synthetic fixtures, local, skipped when absent."""
import os, sys, struct, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_driving_param as D
FX = os.path.expanduser('~/scratch-c6xof/fx/'); PD = os.path.expanduser('~/scratch-c6xof/pd/'); src = FX + 'fe2024_assoc_a.rfa'
if not os.path.exists(src): print('skip'); sys.exit(0)
def parts(p):
    s = SE.Session(p); W = s.ctx.W; t = s.template(2916); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
    i, r, log, q = s.trace(2916); fi, fr, fl, fq = s.trace(17)
    return (s.J.get(zk + W + 8, L), t['hdr'], s.J.get(i, q - i), s.J.get(fi, fq - fi))
fails = 0
with tempfile.TemporaryDirectory() as td:
    for k, v in enumerate((2.5, 3.0, 4.0)):
        tw = PD + 'pd_%d.rfa' % k
        if not os.path.exists(tw): print('skip twin', v); continue
        out = os.path.join(td, '%d.rfa' % k); before = open(src, 'rb').read(); rc = D.main([src, out, '2916', repr(v)])
        ok = rc == 0 and open(src, 'rb').read() == before and parts(out) == parts(tw)
        print('PASS' if ok else 'FAIL', 'ExtH -> %r byte-equal to Revit (Z, header, R, Family)' % v); fails += not ok
    two, twob = PD + 'p2_two.rfa', PD + 'p2_two_b.rfa'      # ExtH drives two extrusions (2916, 2924): Revit moves both; ours must equal Revit for both
    if os.path.exists(two) and os.path.exists(twob):
        out = os.path.join(td, 'two.rfa'); rc = D.main([two, out, '2916', '3.0'])
        def parts2(p, e):
            s = SE.Session(p); W = s.ctx.W; t = s.template(e); zk = t['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]
            i, r, log, q = s.trace(e); fi, fr, fl, fq = s.trace(17)
            return (s.J.get(zk + W + 8, L), t['hdr'], s.J.get(i, q - i), s.J.get(fi, fq - fi))
        ok = rc == 0 and all(parts2(out, e) == parts2(twob, e) for e in (2916, 2924))
        print('PASS' if ok else 'FAIL', 'parameter driving two extrusions: both + Family record byte-equal to Revit'); fails += not ok
    MT = os.path.expanduser('~/scratch-c6xof/mt/')      # 3 types T1 (current, 1.7), T2 (2.0), T3 (1.7, equal to the current value): Revit changes T1 + current only
    if os.path.exists(MT + 'mt_a.rfa') and os.path.exists(MT + 'mt_b.rfa'):
        out = os.path.join(td, 'mt.rfa'); rc = D.main([MT + 'mt_a.rfa', out, '2916', '3.0'])
        ok = rc == 0 and parts(out) == parts(MT + 'mt_b.rfa')
        print('PASS' if ok else 'FAIL', 'multi-type family: current type + type table entry byte-equal to Revit, equal-valued other type untouched'); fails += not ok
    if os.path.exists(MT + 'mt_a.rfa') and os.path.exists(MT + 'mt_c.rfa'):      # non-current type T2 2.0 -> 2.5: Revit changes only T2's slot (+ stamp)
        out = os.path.join(td, 'mtc.rfa'); rc = D.main([MT + 'mt_a.rfa', out, '2916', '2.5', 'T2'])
        ok = rc == 0 and parts(out) == parts(MT + 'mt_c.rfa')
        print('PASS' if ok else 'FAIL', 'non-current type value: Family record byte-equal to Revit, extrusion untouched'); fails += not ok
        ok = D.main([MT + 'mt_a.rfa', os.path.join(td, 'mtx.rfa'), '2916', '2.5', 'NoSuchType']) == 2
        print('PASS' if ok else 'FAIL', 'unknown type name refused'); fails += not ok
    f = FX + 'fe2024_small_a.rfa'
    if os.path.exists(f):
        out = os.path.join(td, 'n.rfa'); ok = D.main([f, out, '2916', '2.5']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'extrusion without a driving parameter refused'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
