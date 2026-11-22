"""# RVT_TEST_TIMEOUT=3600. opusmoves 2026-11-22: a Grid that other elements reference is not moved alone. Revit-made Grid move +1 ft
(twin grid_mv, synthetic house3 2024 template, grid 301556) rewrites the 6 columns naming the grid in a constraint m_geomRef
(m_instOrigin + Trf +dx); GCSTracker and the dimension keep their bytes. The opt-in datum move moved only the grid planes.
Fails without the _grid_dependents guard (301556 accepted); passes with it (refused) while grid 301559 (GCSTracker only) still moves.
Local file only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_LEVELMOVE='1')
F = os.path.expanduser(os.environ.get('GMD_SRC', '~/c2x-diff/grid_mv/base.rte'))
DEP, FREE = int(os.environ.get('GMD_DEP', '301556')), int(os.environ.get('GMD_FREE', '301559'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
try:
    edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': DEP, 'dx': 1.0})])
    print('FAIL grid %d is referenced by columns but its move was accepted' % DEP); sys.exit(1)
except (edit.EditError, NotImplementedError) as x:
    assert 'reference it' in str(x), str(x); print('OK referenced grid refused:', str(x)[:200])
out, _ = edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': FREE, 'dx': 1.0})])
assert out and out != buf, 'control grid move produced no change'
print('OK unreferenced grid %d still moves' % FREE)
