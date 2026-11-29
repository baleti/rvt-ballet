"""c7x-opusmoves 2026-11-29 (queue 46): save gate witness for the opt-in model group move (RVTBALLET_ENABLE_GROUPMOVE=1). On the Revit-made 2024
twin base c7grpmv24c (group 301789 of free FamilyInstances 301563+301564; our output of this move is VM PASS j95, product bytes == edit layer):
(1) the correct output passes save._readback; (2) an output where the group moved but member 301564 stayed behind is REFUSED by the gate (escape
guard: the group outline alone would not show it); (3) without the opt-in the gate keeps refusing the class. Fails before the save.py witness
(case 1 raised 'class ElementGroup has no readable displacement witness'). Skips when the local twin dir is absent."""
import os, sys, glob
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(p))
G = glob.glob(os.path.expanduser('~/c2x-diff/c7grpmv24c/base.*'))
if not G: print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_GROUPMOVE='1', RVT_CORE_NOCACHE='1'); os.environ.pop('RVTBALLET_MOVE_ANY', None)
from rvtballet import edit, save
import rvtedit
src = open(G[0], 'rb').read(); op = edit.validate_op({'op': 'move', 'eid': 301789, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})
def build():
    del edit.MOVE_EXTRA[:]; out, _ = edit.apply_full(src, [op]); return out
good = build(); mem = list(edit.MOVE_EXTRA); assert sorted(mem) == [301563, 301564], mem
save._readback(src, good, [op]); print('1 correct group move passes the gate OK')
_mv = rvtedit.Edit.move
rvtedit.Edit.move = lambda self, eid, *a, **k: None if eid == 301564 else _mv(self, eid, *a, **k)
try: bad = build()
finally: rvtedit.Edit.move = _mv
try: save._readback(src, bad, [op]); raise SystemExit('ESCAPE: group moved without member 301564 passed the gate')
except Exception as x:
    assert 'member 301564' in str(x), str(x)[:300]; print('2 member left behind refused OK:', str(x)[:120])
edit.MOVE_EXTRA[:] = mem; os.environ.pop('RVTBALLET_ENABLE_GROUPMOVE')
try: save._readback(src, good, [op]); raise SystemExit('group move passed the gate without the opt-in')
except Exception as x:
    assert 'no readable displacement witness' in str(x), str(x)[:300]; print('3 refused without opt-in OK')
print('gate group move OK')
