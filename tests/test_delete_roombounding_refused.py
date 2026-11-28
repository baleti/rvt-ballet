"""c3x-opusjudge 2026-11-28: deleting a room-bounding wall in a file with rooms is refused (Revit recomputes the bounded rooms; strict VM twin of the
Room Bounding toggle, c7x j131, 2020 Residential wall 146475: bounded rooms 159906/194972 Area -> 0). Guard called directly (the full path also refuses 146475 for its joins): fails without the guard. Autodesk 2020 Residential sample; skipped when absent."""
import os, sys
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1', RVTBALLET_DELETE_YEAR_ANY='1')
os.environ.pop('RVTBALLET_DELETE_ROOMBOUNDING', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for _l in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(_l))
F = os.path.expanduser('~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt')
if not os.path.exists(F): print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
import rvtedit
ed = rvtedit.Edit(F)      # guard tested directly: wall 146475 is also refused by the join guard on the full path
try:
    edit._delete_roombounding_refuse(ed, 146475, 'SWall'); raise SystemExit('FAIL: room-bounding wall 146475 not refused in a file with rooms')
except edit.EditError as e:
    assert 'bounds rooms' in str(e), str(e); print('OK refused:', str(e)[:120])
S24 = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if os.path.exists(S24): edit._delete_roombounding_refuse(rvtedit.Edit(S24), 585072, 'SWall'); print('OK no-room file not refused')
