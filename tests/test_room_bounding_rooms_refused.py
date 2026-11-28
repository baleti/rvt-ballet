"""c3x-opusjudge 2026-11-28: set_room_bounding refuses files with rooms/spaces/areas. Strict VM twin (c7x j131, Autodesk 2020 Residential sample,
wall 146475 Yes -> No): Revit's own edit sets the bounded rooms 159906 / 194972 to Area 0 (74.41 / 1220.37 before), our byte write kept the old
areas (semantically wrong, opens clean). Fails without the guard (accepted). Structural 2024 (no rooms) is still accepted. Samples; skipped when absent."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_ROOMBOUND'] = '1'; os.environ['RVTBALLET_PRE2024_OPS'] = '1'
os.environ.pop('RVTBALLET_ROOMBOUND_WITH_ROOMS', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for _l in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(_l))
R20 = os.path.expanduser('~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt')
S24 = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not (os.path.exists(R20) and os.path.exists(S24)): print('skip: samples absent'); sys.exit(0)
from rvtballet import edit
op = edit.validate_op({'op': 'set_room_bounding', 'eid': 146475, 'value': False})
try:
    edit.apply_full(open(R20, 'rb').read(), [op]); raise SystemExit('FAIL: Room Bounding change accepted on a file with rooms (2020 Residential 146475)')
except edit.EditError as e:
    assert 'room/space' in str(e), str(e); print('refused:', str(e)[:100])
out = edit.apply_full(open(S24, 'rb').read(), [edit.validate_op({'op': 'set_room_bounding', 'eid': 585072, 'value': False})])[0]
assert out
print('OK rooms file refused; no-room file still accepted')
