"""wall move readback: the writer output (4 face Planes + GLine shifted) passes save._readback, and an unmoved wall declared as moved is refused (a planes-only edit is ignored by Revit: LocationCurve unchanged).
Autodesk Snowdon Facades 2024 sample, isolated wall 802667 (Revit VM: planes-only output opens clean but location unchanged). Offline; memory about 2 GB."""
import os, sys
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_MOVE_ANY='1', RVTEDIT_MOVE_WALL_TOUCH='1', RVTBALLET_SNAPSHOT_CACHE='0')
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.expanduser('~/src/savegate'), HERE]
from rvtballet import save, edit
SRC = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(SRC): print('skip'); raise SystemExit
buf = open(SRC, 'rb').read()
op = edit.validate_op({'op': 'move', 'eid': 802667, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})
ops = edit.compose([op])
nb, _ = edit.apply_full(buf, [op])   # writer today: planes + GLine (sha a9c713c24f1d, Revit VM: location +1 ft exactly)
save._readback(buf, nb, ops)         # consistent output must pass
# negative: a file whose wall did not move (what a planes-only edit looks like to Revit: LocationCurve unchanged) must be refused
try: save._readback(buf, buf, ops); raise SystemExit('FAIL: unmoved wall accepted as a +1 ft move')
except save._import().VerifyFailed: print('OK')
