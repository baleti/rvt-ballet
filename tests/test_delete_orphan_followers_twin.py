"""# RVT_TEST_TIMEOUT=3600. Generic delete removes what loses ALL its references, like Revit. Revit twin opm_fldelw25_935216 (Autodesk Snowdon
Structural 2025, Revit's own Delete of floor 935216): removed = floor + VarSketch/SketchPlane/5 CurveElems + RadialDims 935540/935541 (each
dimensions one sketch curve) + PostedWarningElem 935542 (m_ids [935216]) = 11 ids. Before (c2x-opusmoves 2026-11-27) our generic path left the
dims and the warning and _dangling_net refused the delete; now the removed set equals Revit's. Year gate bypassed for the research check
(RVTBALLET_DELETE_YEAR_ANY=1: 2025 floor delete is not product-enabled). Local Autodesk sample + twin, skipped when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
D = os.path.expanduser('~/c2x-diff/opm_fldelw25_935216/')
if not (os.path.exists(D + 'base.rvt') or os.path.exists(D + 'base.rte')) or not (os.path.exists(D + 'after.rvt') or os.path.exists(D + 'after.rte')): print('skip'); sys.exit(0)
B = D + ('base.rvt' if os.path.exists(D + 'base.rvt') else 'base.rte'); A = D + ('after.rvt' if os.path.exists(D + 'after.rvt') else 'after.rte')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_YEAR_ANY='1', RVT_CORE_NOCACHE='1')
import subprocess, json
# c6x-opusfams item 99: Revit's removed set is computed in a child process so its two full x-caches are freed before apply_full (one process
# held all three and was OOM-killed at the 6G job cap)
_c = "import sys, json, rvt_xcache; ids = lambda p: {int(k[0]) for k in rvt_xcache.get_x_ro(p)['recs']}; print(json.dumps(sorted(ids(sys.argv[1]) - ids(sys.argv[2]))))"
revit = json.loads(subprocess.run([sys.executable, '-c', _c, B, A], capture_output=True, text=True, check=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join([R] + [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]))).stdout.strip().splitlines()[-1])
from rvtballet import edit
try: out, gone = edit.apply_full(open(B, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 935216})])
except edit.EditError as x: print('FAIL refused:', str(x)[:300]); sys.exit(1)
if sorted(gone) != revit or not {935540, 935541, 935542} <= set(revit): print('FAIL ours', sorted(gone), 'revit', revit); sys.exit(1)
print('OK floor 935216 delete removes', len(gone), 'ids == Revit twin (incl. RadialDims 935540/935541, warning 935542)')
