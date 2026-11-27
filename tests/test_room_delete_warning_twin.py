"""# RVT_TEST_TIMEOUT=2400. Room delete removes the room's PostedWarningElem like Revit. Revit twin opm_rmdel25_302644 (Autodesk Construction
2025 template + one API room 302644, then Revit's own Delete): removed = room 302644, LevelRoomPlan 302645 and PostedWarningElem 302646
(m_pWarning.m_roomIds == [302644]). Before (c2x-opusmoves 2026-11-27) our cascade removed only 302644/302645 and left the warning naming a
deleted room. Local Revit-made witness (~/c2x-diff), skipped when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
D = os.path.expanduser('~/c2x-diff/opm_rmdel25_302644/')
if not (os.path.exists(D + 'base.rte') and os.path.exists(D + 'after.rte')): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ANY='1', RVTBALLET_DELETE_ROOM_CASCADE='1', RVT_CORE_NOCACHE='1')
from rvtballet import edit
import rvt_xcache
ids = lambda p: {int(k[0]) for k in rvt_xcache.get_x_ro(p)['recs']}
revit_gone = sorted(ids(D + 'base.rte') - ids(D + 'after.rte'))
out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 302644})])
if sorted(gone) != revit_gone or revit_gone != [302644, 302645, 302646]: print('FAIL ours', sorted(gone), 'revit', revit_gone); sys.exit(1)
print('OK room 302644 delete removes', sorted(gone), '== Revit twin (incl. PostedWarningElem 302646)')
