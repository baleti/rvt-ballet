"""c6x-opusfams 2026-12-02 item 75: extrusion end edits with a non-zero start must store the GEOMETRY as Revit does: geometry start + (end - start) in
doubles (start 0.4: 1.7 -> 1.8 stores 1.7999999999999998, depth 1.4), the parameter value in the R record. Before the fix every Material twin (2020-2026)
differed from Revit by 1 ulp in the element header (Outline z max) and the zone item; a record-only compare missed it. Compared here at element header +
zone item + record level (tools/rfa_twin_compare.py) against Revit-made twins (local fixtures, skipped when absent)."""
import os, sys, json, tempfile, io, contextlib
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
import rfa_set_extrusion_end as EXT, rfa_twin_compare as TC
MA = os.path.expanduser('~/scratch-c6xof/ma/'); fails = ran = 0
cases = [('ma_a.rfa', 'ma_b.rfa', 2916)]
for y in (2020, 2021, 2022, 2023, 2025, 2026):
    j = MA + 'my%d_a_ours_b.json' % y
    if os.path.exists(j): cases.append(('my%d_a.rfa' % y, 'my%d_b.rfa' % y, json.load(open(j))[0]['eid']))
with tempfile.TemporaryDirectory() as td:
    for a, b, eid in cases:
        if not (os.path.exists(MA + a) and os.path.exists(MA + b)): continue
        ran += 1; out = os.path.join(td, b)
        with contextlib.redirect_stdout(io.StringIO()): rc = EXT.main([MA + a, out, str(eid), '1.8'])
        d = TC.compare(out, MA + b) if rc == 0 else ['refused']
        ok = not d; fails += not ok
        print('PASS' if ok else 'FAIL', '%s -> 1.8 vs Revit twin %s: %s' % (a, b, 'header+item+record equal' if ok else d[:4]))
print('RESULT', 'PASS' if ran and not fails else ('SKIP' if not ran else 'FAIL')); sys.exit(1 if fails else 0)
