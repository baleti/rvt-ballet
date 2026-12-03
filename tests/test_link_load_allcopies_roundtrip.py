"""c3x-rvtlink: unload of a multi-partition link type clears both partition copies' flag (2026 Electrical local sample, skipped if absent).
c6x-opusfams 2026-12-03: unload now also stubs the extents cache like Revit (OPUS-FAMS 46), and a reload of a stubbed type is refused (Revit 2025 VM:
the extents are not rebuilt then, even by Revit's Reload); so the reload half now asserts the refusal, file untouched."""
import os, sys, tempfile
SEED = os.path.expanduser('~/c5x-link/y2526b/e26_seed.rvt')
if not os.path.exists(SEED): print('SKIP'); sys.exit(0)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
import rvtedit
from rvtballet import edit
d = tempfile.mkdtemp(); a = os.path.join(d, 'a.rvt'); b = os.path.join(d, 'b.rvt')
edit._apply_rvtedit(SEED, a, [{'op': 'set_link_load', 'eid': 1362427, 'value': 0}])
e = rvtedit.Edit(a)
for q in sorted({str(q) for q, *_ in e.g.e.m.find(1362427)}):
    os.environ['PART'] = q; log = rvtedit.Edit(a).g.e.trace(1362427)[3]
    f = [l[4] for l in log if 'm_shouldLoadSource' in l[1]]; print(q, f); assert f and all(str(v) in ('0', 'False') for v in f), q
os.environ.pop('PART', None)
try: edit._apply_rvtedit(a, b, [{'op': 'set_link_load', 'eid': 1362427, 'value': 1}]); raise SystemExit('reload of a stubbed link type accepted')
except edit.EditError as x: assert 'stub' in str(x), x
assert not os.path.exists(b) or os.path.getsize(b) == 0, 'refused reload left an output'
print('OK unload clears all copies; reload of the stubbed type refused')
