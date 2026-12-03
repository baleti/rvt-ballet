"""# RVT_TEST_TIMEOUT=3600. Removing a Revit link INSTANCE deletes its Copy/Monitor record too, like Revit. Revit twin of_lkdelI (Autodesk Snowdon
HVAC 2024, Revit's own Delete(RvtLinkInstance 1525764)): removed = the instance + CopyWatchProperties 1525765 (every m_elemId = the instance; it
also names the link type and host elements, which stay), 0 surviving elements change. Before (c6x-opusfams 2026-12-03, item 88) our generic
delete refused it ('surviving record 1525765 still names the delete set'). Deleting the link TYPE (Revit also rewrites TransmissionData and
removes the instance + CWP) stays refused. Delete overrides set for the research check. Local Autodesk sample + twin, skipped when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
D = os.path.expanduser('~/c2x-diff/of_lkdelI/')
if not (os.path.exists(D + 'base.rvt') and os.path.exists(D + 'after.rvt')): print('skip'); sys.exit(0)
B, A = D + 'base.rvt', D + 'after.rvt'
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ANY='1', RVTBALLET_DELETE_YEAR_ANY='1', RVT_CORE_NOCACHE='1')
from rvtballet import edit
import rvt_xcache
ids = lambda p: {int(k[0]) for k in rvt_xcache.get_x_ro(p)['recs']}
revit = sorted(ids(B) - ids(A)); src = open(B, 'rb').read()
try: out, gone = edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': 1525764})])
except edit.EditError as x: print('FAIL refused:', str(x)[:300]); sys.exit(1)
if sorted(gone) != revit or revit != [1525764, 1525765]: print('FAIL ours', sorted(gone), 'revit', revit); sys.exit(1)
print('OK link instance 1525764 delete removes', sorted(gone), '== Revit twin (instance + CopyWatchProperties)')
try:
    edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': 1525763})]); print('FAIL link type delete accepted (Revit rewrites TransmissionData: not reproduced)'); sys.exit(1)
except edit.EditError as x: print('OK link type delete refused:', str(x)[:160])
print('RESULT PASS')
