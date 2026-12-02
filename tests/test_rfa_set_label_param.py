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
            if b == 'bc' and y in ('2022', '2023'):      # 4-byte-id Z item: end 3.0 = profile width, value matching ambiguous -> must refuse, nothing written
                ok = rc == 2 and not os.path.exists(out); print('PASS' if ok else 'FAIL', y, 'b -> bc refused (value collision in a value-matched Z item)'); fails += not ok; continue
            ok = rc == 0 and recs(out) == recs(tw); print('PASS' if ok else 'FAIL', y, '%s -> %s: equal to Revit twin' % (a, b)); fails += not ok
    if os.path.exists(LD + 'ld_a.rfa'):
        ran += 1; out = os.path.join(td, 'u.rfa'); ok = LP.main([LD + 'ld_a.rfa', out, '665', '2.2']) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'unlabelled dimension refused'); fails += not ok
    f = os.path.expanduser('~/scratch-c6xof/fx/fe2024_small_a.rfa')
    if os.path.exists(f):
        ran += 1; ok = LP.main([f, os.path.join(td, 'n.rfa'), '2916', '2.0']) == 2
        print('PASS' if ok else 'FAIL', 'non-dimension element refused'); fails += not ok
print('RESULT', 'PASS' if ran and not fails else ('SKIP' if not ran else 'FAIL')); sys.exit(1 if fails else 0)
