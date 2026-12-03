"""rfa_set_label_param (c6x-opusfams 2026-12-02 items 66-68): label-driven family edit (dimension labelled H drives reference plane 'Top', extrusion top locked to it).
Revit 2024 twins (local, skipped when absent): ld_a -> ld_b (H 3.0), ld_a -> ld_c (H 2.2): every record equal (Family, plane, alignment, dimension, extrusion,
4 family sketches incl. 3 inserted solver guess caches, extrusion header regen parents), and ld_b -> ld_bc (H 2.2, second edit: guess use counts +1,
the end 3.0 collides with the profile width; located by field). Compared at element header + zone item + record level. Unlabelled dimension refused."""
import os, sys, tempfile, json
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
from rvtballet import segedit as SE
import rfa_set_label_param as LP
LD = os.path.expanduser('~/scratch-c6xof/ld/'); fails = 0; ran = 0
def recs(p):
    s = SE.Session(p); o = {}
    for e in sorted(s.known_ids()):
        try: T = s.template(e); i, r, l, q = s.trace(e); o[e] = (T['hdr'], T['item'], s.J.get(i + 4, q - i - 4))
        except Exception:
            try: i, r, l, q = s.trace(e); o[e] = s.J.get(i + 4, q - i - 4)
            except Exception: o[e] = None
    return o
with tempfile.TemporaryDirectory() as td:
    for a, b, v in (('ld_a', 'ld_b', 3.0), ('ld_a', 'ld_c', 2.2), ('ld_b', 'ld_bc', 2.2)):
        if not (os.path.exists(LD + a + '.rfa') and os.path.exists(LD + b + '.rfa')): continue
        ran += 1; before = open(LD + a + '.rfa', 'rb').read(); out = os.path.join(td, b + '.rfa'); rc = LP.main([LD + a + '.rfa', out, '2923', repr(v)])
        ok = rc == 0 and open(LD + a + '.rfa', 'rb').read() == before and recs(out) == recs(LD + b + '.rfa')
        print('PASS' if ok else 'FAIL', '%s -> H %r: every record equal to Revit twin %s' % (a, v, b)); fails += not ok
    # item 72: per-year Revit twins ld<YEAR>_{a,b,c,bc} (dimension id per year in dims.json); a year counts only when the tool admits it (LP.YEARS)
    DJ = LD + 'dims.json'; DIMS = json.load(open(DJ)) if os.path.exists(DJ) else {}
    for y in sorted(DIMS):
        if y not in LP.YEARS: continue
        for a, b, v in (('a', 'b', 3.0), ('a', 'c', 2.2), ('b', 'bc', 2.2)):
            src, tw = LD + 'ld%s_%s.rfa' % (y, a), LD + 'ld%s_%s.rfa' % (y, b)
            if not (os.path.exists(src) and os.path.exists(tw)): continue
            ran += 1; out = os.path.join(td, 'y%s%s.rfa' % (y, b)); rc = LP.main([src, out, str(DIMS[y]), repr(v)])
            ok = rc == 0 and recs(out) == recs(tw); print('PASS' if ok else 'FAIL', y, '%s -> %s: equal to Revit twin' % (a, b)); fails += not ok
    # item 83: OFFSET BASE (Revit 2024 twins ~/scratch-c6xof/lo: base plane at 0.5, extrusion 0.5..2.2, lu = start unlocked, lo = start locked to the base by a
    # second Alignment). Revit's new plane height comes from its constraint solver (1-3 ulp off every closed form), so these are compared ulp-bounded
    # (rfa_twin_compare.compare_ulp: doubles <= 4 ulp, content stamps, per-session AutoJoinTracker order); everything else, incl. headers, must be equal.
    # lo checks the extra regen parent (base plane) Revit adds when the bottom is locked. e/f/cg/g twins were made in a new Revit session.
    import rfa_twin_compare as TC
    LO = os.path.expanduser('~/scratch-c6xof/lo/')
    for n, dim in (('lu', '2924'), ('lo', '2925')):
        for a, b, v in (('a', 'c', 2.2), ('a', 'e', 1.2), ('a', 'f', 2.6), ('c', 'cg', 1.0), ('a', 'g', 0.9)):
            src, tw = LO + '%s_%s.rfa' % (n, a), LO + '%s_%s.rfa' % (n, b)
            if not (os.path.exists(src) and os.path.exists(tw)): continue
            ran += 1; before = open(src, 'rb').read(); out = os.path.join(td, 'o%s%s.rfa' % (n, b)); rc = LP.main([src, out, dim, repr(v)])
            ok = rc == 0 and open(src, 'rb').read() == before and TC.compare_ulp(out, tw) == []
            print('PASS' if ok else 'FAIL', 'offset base %s %s -> %s (H %r): equal to Revit twin up to solver ulps' % (n, a, b, v)); fails += not ok
        src = LO + '%s_a.rfa' % n
        if os.path.exists(src):      # H 3.0 -> end 3.5 sits on a Z state cell edge: refused, nothing written
            ran += 1; out = os.path.join(td, 'r%s.rfa' % n); ok = LP.main([src, out, dim, '3.0']) == 2 and not os.path.exists(out)
            print('PASS' if ok else 'FAIL', 'offset base %s end on a Z cell edge refused' % n); fails += not ok
            keep = LP.OFFSET_YEARS; LP.OFFSET_YEARS = set(); out = os.path.join(td, 'y%s.rfa' % n)      # year gate: offset base only on proven years
            ok = LP.main([src, out, dim, '2.2']) == 2 and not os.path.exists(out); LP.OFFSET_YEARS = keep; ran += 1
            print('PASS' if ok else 'FAIL', 'offset base %s refused outside OFFSET_YEARS' % n); fails += not ok
    # item 85: per-year offset-base twins (~/scratch-c6xof/loy, ids from loy.log): reopen edit (lo a -> c) and second edit (lu b -> bc) per year
    LY = os.path.expanduser('~/scratch-c6xof/loy/')
    if os.path.exists(LY + 'loy.log'):
        import re
        for m in re.finditer(r'^(20\d\d) (lu|lo) .*?DIM (\d+)', open(LY + 'loy.log').read(), re.M | re.S):
            y, n, dim = m.groups(); a, b, v = ('a', 'c', 2.2) if n == 'lo' else ('b', 'bc', 1.0)
            src, tw = LY + '%s%s_%s.rfa' % (n, y, a), LY + '%s%s_%s.rfa' % (n, y, b)
            if not (os.path.exists(src) and os.path.exists(tw)): continue
            ran += 1; out = os.path.join(td, 'y%s%s%s.rfa' % (n, y, b)); ok = LP.main([src, out, dim, repr(v)]) == 0 and TC.compare_ulp(out, tw) == []
            print('PASS' if ok else 'FAIL', 'offset base %s %s %s -> %s: equal to Revit twin up to solver ulps' % (y, n, a, b)); fails += not ok
    # item 86: r1 = dimension drawn top -> base (stored base-first; ulp-equal like lu); r2 = base plane NEWER than the top plane: Revit moves the base
    # (0.5 -> 1.0 for H 1.2), so the tool must refuse (moving the top would be a semantically wrong file)
    LR = os.path.expanduser('~/scratch-c6xof/lr/')
    for a, b, v in (('a', 'b', 1.2), ('a', 'c', 2.2), ('b', 'bc', 1.0)):
        src, tw = LR + 'r1_%s.rfa' % a, LR + 'r1_%s.rfa' % b
        if not (os.path.exists(src) and os.path.exists(tw)): continue
        ran += 1; out = os.path.join(td, 'r1%s.rfa' % b); ok = LP.main([src, out, '2924', repr(v)]) == 0 and TC.compare_ulp(out, tw) == []
        print('PASS' if ok else 'FAIL', 'r1 %s -> %s: equal to Revit twin up to solver ulps' % (a, b)); fails += not ok
    if os.path.exists(LR + 'r2_a.rfa'):
        ran += 1; out = os.path.join(td, 'r2.rfa'); ok = LP.main([LR + 'r2_a.rfa', out, '2924', '1.2']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'r2 (base newer: Revit moves the base) refused'); fails += not ok
    if os.path.exists(LD + 'ld_a.rfa'):
        import io, contextlib; _b = io.StringIO()
        with contextlib.redirect_stdout(_b): _rc = LP.main([LD + 'ld_a.rfa', os.path.join(td, 'u.rfa'), '665', '2.2'])
        ran += 1; ok = _rc == 2 and not os.path.exists(os.path.join(td, 'u.rfa')) and 'not labelled' in _b.getvalue()      # item 106: says so
        print('PASS' if ok else 'FAIL', 'unlabelled dimension refused'); fails += not ok
    # items 90/91 (c6x-opusfams 2026-12-03): fixture on the Autodesk sample family (other sketches, an ArcAlignment): Revit twins ls20/ls24.
    # Rules: only the LAST VarSketchGuess use count + 1; ArcAlignment first segment id + 1. The first label edit makes Revit insert an
    # (extrusion, End) entry into the Family's m_paramExprs: not reproduced, so a->b must be refused; b->bc must equal Revit byte for byte.
    # 2020 is outside YEARS: compared with module-level opt-ins only (the product gate stays 2021+).
    LS = os.path.expanduser('~/scratch-c6xof/ld20/')
    import rfa_set_driving_param as DP, rfa_twin_compare as TC2
    for n, dim, y in (('ls24', '7669', None), ('ls20', '7439', '2020')):
        if not os.path.exists(LS + n + '_bc.rfa'): continue
        y0, b0 = set(LP.YEARS), set(DP.BLANK_MIRROR_YEARS)
        if y: LP.YEARS = LP.YEARS | {y}; DP.BLANK_MIRROR_YEARS = DP.BLANK_MIRROR_YEARS | {y}
        try:
            ran += 1; out = os.path.join(td, n + 'ab.rfa'); ok = LP.main([LS + n + '_a.rfa', out, dim, '3.0']) == 2 and not os.path.exists(out)
            print('PASS' if ok else 'FAIL', '%s first label edit refused (Revit inserts a paramExprs entry)' % n); fails += not ok
            ran += 1; out = os.path.join(td, n + 'bc.rfa'); ok = LP.main([LS + n + '_b.rfa', out, dim, '2.2']) == 0 and TC2.compare(out, LS + n + '_bc.rfa') == []
            print('PASS' if ok else 'FAIL', '%s b -> bc equal to Revit twin (sketch last guess, arc alignment id)' % n); fails += not ok
        finally: LP.YEARS = y0; DP.BLANK_MIRROR_YEARS = b0
    if os.path.exists(LS + 'ls20_b.rfa'):
        ran += 1; ok = LP.main([LS + 'ls20_b.rfa', os.path.join(td, 'g20.rfa'), '7439', '2.2']) == 2
        print('PASS' if ok else 'FAIL', '2020 still refused by the product year gate'); fails += not ok
    f = os.path.expanduser('~/scratch-c6xof/fx/fe2024_small_a.rfa')
    if os.path.exists(f):
        ran += 1; ok = LP.main([f, os.path.join(td, 'n.rfa'), '2916', '2.0']) == 2
        print('PASS' if ok else 'FAIL', 'non-dimension element refused'); fails += not ok
print('RESULT', 'PASS' if ran and not fails else ('SKIP' if not ran else 'FAIL')); sys.exit(1 if fails else 0)
