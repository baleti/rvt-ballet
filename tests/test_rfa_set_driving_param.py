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
    DY = os.path.expanduser('~/scratch-c6xof/dy/')      # item 51: Revit FamilyManager.Set twins per year (synthetic families made by Revit of that year)
    def recs(p):
        s_ = SE.Session(p); o_ = {}
        for e_ in sorted(s_.known_ids()):
            try: i_, r_, l_, q_ = s_.trace(e_); o_[e_] = s_.J.get(i_ + 4, q_ - i_ - 4)      # from the id on: Revit's re-ordering rewrites only the 4-byte previous-record-size prefix
            except Exception: o_[e_] = None
        return o_
    for y, e in (('2021', 2749), ('2022', 2814), ('2023', 2905), ('2025', 2927), ('2026', 2938)):
        for sr, tw, args in (('a', 'b', ['3.0']), ('m', 'mb', ['3.0']), ('m', 'mc', ['2.5', 'T2'])):
            a_, b_ = DY + 'dp%s_%s.rfa' % (y, sr), DY + 'dp%s_%s.rfa' % (y, tw)
            if not (os.path.exists(a_) and os.path.exists(b_)): continue
            out = os.path.join(td, 'y%s%s.rfa' % (y, tw)); before = open(a_, 'rb').read(); rc = D.main([a_, out, str(e)] + args)
            if rc == 2 and tw == 'mc' and y in ('2021', '2022', '2023') and not os.path.exists(out) and open(a_, 'rb').read() == before:
                print('PASS %s %s refused cleanly (pre-2024 segment writer cannot fit the grown member)' % (y, tw)); continue
            ok = rc == 0 and open(a_, 'rb').read() == before and recs(out) == recs(b_)
            print('PASS' if ok else 'FAIL', '%s %s: every record equal to Revit twin (ids on)' % (y, tw)); fails += not ok
    FO = os.path.expanduser('~/scratch-c6xof/fo/')      # item 52: formulas (Revit 2024): g_a Dbl = ExtH * 2 (Revit's g_b moves Dbl too), f_a ExtH = Base + 0.5
    for nm, why in (('g_a.rfa', 'another parameter is a formula of the driving one'), ('f_a.rfa', 'the driving parameter is a formula')):
        if os.path.exists(FO + nm):
            before = open(FO + nm, 'rb').read(); out = os.path.join(td, 'fo' + nm); rc = D.main([FO + nm, out, '2916', '3.0'])
            ok = rc == 2 and not os.path.exists(out) and open(FO + nm, 'rb').read() == before
            print('PASS' if ok else 'FAIL', 'refused: %s' % why); fails += not ok
    IS = os.path.expanduser('~/scratch-c6xof/is/')      # item 57/58 (Revit 2024): i_a instance parameter IH drives the end (twin i_b); s_a ExtS drives the START too (2 associations)
    if os.path.exists(IS + 'i_a.rfa') and os.path.exists(IS + 'i_b.rfa'):
        out = os.path.join(td, 'ia.rfa'); rc = D.main([IS + 'i_a.rfa', out, '2916', '3.0'])
        ok = rc == 0 and recs(out) == recs(IS + 'i_b.rfa')
        print('PASS' if ok else 'FAIL', 'instance parameter driving the end: every record equal to Revit twin'); fails += not ok
    if os.path.exists(IS + 's_a.rfa'):
        before = open(IS + 's_a.rfa', 'rb').read(); out = os.path.join(td, 'sa.rfa'); rc = D.main([IS + 's_a.rfa', out, '2916', '3.0'])
        ok = rc == 2 and not os.path.exists(out) and open(IS + 's_a.rfa', 'rb').read() == before
        print('PASS' if ok else 'FAIL', 'extrusion with start + end associations refused'); fails += not ok
    for y, e in (('2021', 7497), ('2022', 7562), ('2023', 7651), ('2024', 7662), ('2025', 7672), ('2026', 7681)):      # items 59/61: stripped Autodesk sample (blank-named type ' ' + 3 named + T2/T3): Revit mirrors every type edit into ' '
        for sr, tw, args in (('a', 'b', ['3.0']), ('m', 'mb', ['3.0']), ('m', 'mc', ['2.5', 'T2'])):
            a_, b_ = DY + 'dq%s_%s.rfa' % (y, sr), DY + 'dq%s_%s.rfa' % (y, tw)
            if not (os.path.exists(a_) and os.path.exists(b_)): continue
            out = os.path.join(td, 'q%s%s.rfa' % (y, tw)); rc = D.main([a_, out, str(e)] + args)
            ok = rc == 0 and recs(out) == recs(b_)
            print('PASS' if ok else 'FAIL', '%s %s blank-type family: every record equal to Revit twin' % (y, tw)); fails += not ok
    a_ = DY + 'dq2020_m.rfa'      # item 59: blank type name ' ' (Autodesk 2020 sample): refused even with the year gate opened
    if os.path.exists(a_):
        keep = D.DP_YEARS; D.DP_YEARS = keep | {'2020'}
        try:
            before = open(a_, 'rb').read(); out = os.path.join(td, 'q.rfa'); rc = D.main([a_, out, '7432', '2.5', 'T2'])
            ok = rc == 2 and not os.path.exists(out) and open(a_, 'rb').read() == before
        finally: D.DP_YEARS = keep
        print('PASS' if ok else 'FAIL', 'type table with a blank type name refused in 2020 (Revit 2020 writes only the blank entry)'); fails += not ok
    a_ = DY + 'dp2020_a.rfa'      # 2020: Revit's twin also rewrites other sketches + Family fields (sample base): must stay refused
    if os.path.exists(a_):
        before = open(a_, 'rb').read(); out = os.path.join(td, 'y2020.rfa'); rc = D.main([a_, out, '7428', '3.0'])
        ok = rc == 2 and not os.path.exists(out) and open(a_, 'rb').read() == before
        print('PASS' if ok else 'FAIL', '2020 refused (twin differs), source untouched'); fails += not ok
    f = FX + 'fe2024_small_a.rfa'
    if os.path.exists(f):
        out = os.path.join(td, 'n.rfa'); ok = D.main([f, out, '2916', '2.5']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'extrusion without a driving parameter refused'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
