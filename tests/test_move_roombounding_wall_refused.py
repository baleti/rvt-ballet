"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 74: a move or rotate of a room-bounding wall (HostObj.m_roomBounding = 1) in a file with
rooms or spaces had no guard (delete and set_room_bounding refuse it). Revit recomputes the boundary, area and volume of the rooms/spaces the
wall bounds when it moves (VM twin c7x j131, Room Bounding toggle on the Autodesk 2020 Residential sample: bounded areas changed); a byte
move leaves them stale, so the file opens clean but is semantically wrong. Fails without edit._move_roombounding_refuse (accepted), passes
with it (refused, source untouched). Revit 2026 twin j117 (local, made from the Autodesk Facades 2026 sample by tools/rvt_diff_vm.py: 4 walls
+ addroomwl, then movenewwall:1:0): Revit's own +1 ft move of room-bounding wall 1412804 changes room 1412805 area 399 -> 380, perimeter 80 -> 78.
The same wall in the twin's no-room base (Revit resave of the sample, 0 rooms, where the wall-move VM PASSes are) is not refused by this rule.
Inputs stay local; skipped when absent (RBW_DIR)."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTEDIT_MOVE_WALL_TOUCH='1', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMBOUNDING', 'RVTBALLET_DELETE_ROOMBOUNDING', 'RVTBALLET_ROOMBOUND_WITH_ROOMS'): os.environ.pop(k, None)
from rvtballet import edit
D = os.path.expanduser(os.environ.get('RBW_DIR', '~/c2x-diff/c7rbw26a'))
ROOMF, WALL = os.path.join(D, 'after.rvt'), 1412804
NOROOMF, FWALL = os.path.join(D, 'base.rvt'), 802667
ran = 0


def run(f, op):
    buf = open(f, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h, 'source changed'
    return r


if os.path.exists(ROOMF):
    for op in ({'op': 'move', 'eid': WALL, 'dx': 1.0}, {'op': 'rotate', 'eid': WALL, 'deg': 90}):
        r = run(ROOMF, op)
        assert r and 'bounds rooms' in r, 'ESCAPE: %s of room-bounding wall %d in a file with a room not refused by the room rule: %r' % (op['op'], WALL, r)
        print('OK', op['op'], 'refused:', r[:160])
    ran += 1
if os.path.exists(NOROOMF):
    r = run(NOROOMF, {'op': 'move', 'eid': FWALL, 'dx': 1.0})
    assert r is None or 'bounds rooms' not in r, 'over-refusal: wall %d in a file with 0 rooms refused by the room rule: %r' % (FWALL, r)
    print('OK no-room file not refused by the room rule:', (r or 'accepted')[:120]); ran += 1
print('skip' if not ran else 'pass')
