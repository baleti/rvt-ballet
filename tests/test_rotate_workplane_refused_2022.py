"""# RVT_TEST_TIMEOUT=1500. A Z rotation of a work-plane-based family instance (m_workPlaneBased=1, hosted on a SketchPlane) is refused.
Evidence: the Revit 2022 VM twin (rvt_diff_vm 'rotate:ID:90' on the Autodesk Arch_Link 2022 sample, shade support 254131) rolled the rotate back with
"Can't rotate element into this position" while the writer used to accept it (gate gap found by c2x-rvtdiff 2026-11-26). Skip when the local sample copy is absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit')
for p in ('~/rvt-research/write-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
src = os.path.expanduser(os.environ.get('WP22_SRC', '~/c2x-diff/fl22src.rvt'))
if not os.path.exists(src): print('skip'); sys.exit(0)
from rvtballet import edit
try:
    edit.apply_full(open(src, 'rb').read(), [edit.validate_op({'op': 'rotate', 'eid': 254131, 'deg': 90.0})])
except edit.EditError as e:
    assert 'work-plane-based' in str(e), str(e); print('OK refused:', str(e)[:90]); sys.exit(0)
print('FAIL: rotate of a work-plane-based instance was accepted'); sys.exit(1)
