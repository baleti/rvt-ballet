"""rfa_set_extrusion_start must refuse a start edit that crosses the Z state word rules Revit applies (rfa_set_extrusion_end b3c8412): start + end changing
sign (0x04 bit), a depth over 2.9 ft before or after (0x08 / 0x01 bits seen from depth 3.6), a source carrying those bits. Before 2026-12-02 the tool had none
of these guards and wrote such edits with a stale word. Revit-made synthetic fixtures (local, skipped when absent): ~/scratch-c6xof/fx/fe2024_{small_a,big_b,neg_a}.rfa."""
import os, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
import rfa_set_extrusion_start as T
FX = os.path.expanduser('~/scratch-c6xof/fx'); EID = 2916
cases = [('fe2024_small_a.rfa', -1.95, 'depth 1.3 -> 3.65 with start + end 2.1 -> -0.25'), ('fe2024_small_a.rfa', -1.5, 'depth 1.3 -> 3.2'),
         ('fe2024_big_b.rfa', 0.6, 'source depth 9.6 (state bit 0x01)'), ('fe2024_neg_a.rfa', -2.5, 'source start + end < 0 (state bit 0x04)')]
fails = 0
with tempfile.TemporaryDirectory() as td:
    for k, (f, new, what) in enumerate(cases):
        p = os.path.join(FX, f)
        if not os.path.exists(p): print('skip', what); continue
        out = os.path.join(td, '%d.rfa' % k); ok = T.main([p, out, str(EID), str(new)]) == 2 and not os.path.exists(out)
        print('PASS' if ok else 'FAIL', 'refused:', what); fails += not ok
    p = os.path.join(FX, 'fe2024_small_a.rfa')
    if os.path.exists(p):      # shallow control still accepted (depth 1.3 -> 1.1)
        out = os.path.join(td, 'c.rfa'); ok = T.main([p, out, str(EID), '0.6']) == 0
        print('PASS' if ok else 'FAIL', 'shallow start edit accepted'); fails += not ok
print('RESULT', 'FAIL' if fails else 'PASS'); sys.exit(1 if fails else 0)
