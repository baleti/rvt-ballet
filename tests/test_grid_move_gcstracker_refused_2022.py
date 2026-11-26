"""# RVT_TEST_TIMEOUT=3600. c2x-rvtdiff 2026-11-26: Revit-made +1 ft x move of grid 315718 (Arch_Link 2022 Autodesk sample, twin opm_gmv22_315718)
rewrites the GCSTracker grid-intersection cache (GridIntRef m_gridIntRefType 1->2, offsets, dists, GridIntersection.m_x) besides the grid.
The writer used to accept the move (no element referenced the grid except the GCSTracker, which was exempt) and left that cache stale.
Fails without the nonzero-GridIntRef rule in edit._grid_dependents (move accepted); passes with it (refused). Local file only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_LEVELMOVE='1', RVTBALLET_SKETCHMOVE_4B='1')
F = os.path.expanduser(os.environ.get('GCS_SRC', '~/c2x-diff/opm_flmv22_255165/base.rvt'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
try:
    edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'move', 'eid': 315718, 'dx': 1.0})])
    print('FAIL grid 315718: move accepted but Revit also rewrites the GCSTracker intersection cache'); sys.exit(1)
except (edit.EditError, NotImplementedError) as x:
    assert 'GCSTracker' in str(x), str(x); print('OK refused:', str(x)[:160])
