"""# RVT_TEST_TIMEOUT=1200. The Revit-cascade level delete (RVTBALLET_DELETE_LEVEL_CASCADE=1) on the Construction 2026 template both GROWS
a surviving record (2609, view-range rewrite, 332 -> 402 bytes) and deletes the records right after it. edit-lab rvtgen_e.delete wrote
the CAPTURED original A link (332) over the successor, so the record chain had a stale back-link (write-lab vcheck: 'records whose
successor A != L'); Revit 2026 tolerated it (opm_lvldel26_2607_edit VM PASS), the writer must not rely on that (c5x-opusdiag 2026-11-23).
Local Autodesk template + write-lab vcheck walker; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte'); WL = os.path.expanduser('~/rvt-research/write-lab')
if not (os.path.exists(F) and os.path.exists(os.path.join(WL, 'vcheck.py'))): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_LEVEL_CASCADE='1')
from rvtballet import edit
sys.path.insert(0, WL); import vcheck as V
out, gone = edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 2607})])
o = tempfile.mktemp(suffix='.rte', prefix='lvlchain-'); open(o, 'wb').write(out)
try:
    w, _ = V.walk_all(V.analyse(o)); bad = w['badL']; ad = w['badad']
finally: os.remove(o)
print('removed', len(gone), 'stale A links', bad, 'bad Adler', ad)
if bad or ad: print('FAIL'); sys.exit(1)
print('OK level cascade delete keeps the record chain consistent')
