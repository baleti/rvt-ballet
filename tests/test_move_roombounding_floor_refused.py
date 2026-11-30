"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 92: a room-bounding floor/roof/ceiling (HostObj.m_roomBounding = 1) bounds room VOLUME;
Revit recomputes the rooms' volume when it moves, a byte move leaves it stale (file opens clean, semantically wrong). The q74 room rule
(edit._move_roombounding_refuse) covered walls only; ROOMBOUND_MOVE_CLASSES extends it to Floor/ProfileRoof/ExtrusionRoof/Ceiling.
Fails without the extension (move accepted in a file with a room), passes with it (refused, source untouched); the same element in the
no-room base is still accepted. Input: local Revit 2026 twin made from the Autodesk Facades 2026 sample by tools/rvt_diff_vm.py
(4 walls + addroomwl); skipped when absent (RBW_DIR)."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMBOUNDING', 'RVTBALLET_DELETE_ROOMBOUNDING', 'RVTBALLET_ROOMBOUND_WITH_ROOMS'): os.environ.pop(k, None)
from rvtballet import edit
D = os.path.expanduser(os.environ.get('RBW_DIR', '~/c2x-diff/c7rbw26a'))
ROOMF, NOROOMF = os.path.join(D, 'after.rvt'), os.path.join(D, 'base.rvt')
ELEM = int(os.environ.get('RBF_EID', '1248098'))      # ProfileRoof of the twin: accepted pre-fix (ESCAPE, j123), Revit move twin opm_romv1248098 exists


def run(f, op):
    buf = open(f, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h, 'source changed'
    return r


if not (ELEM and os.path.exists(ROOMF)): print('skip'); sys.exit(0)
r = run(ROOMF, {'op': 'move', 'eid': ELEM, 'dx': 1.0})
assert r and 'bounds rooms' in r, 'ESCAPE: move of room-bounding floor/roof %d in a file with a room not refused by the room rule: %r' % (ELEM, r)
print('OK refused:', r[:160])
if os.path.exists(NOROOMF):
    r = run(NOROOMF, {'op': 'move', 'eid': ELEM, 'dx': 1.0})
    assert r is None or 'bounds rooms' not in r, 'over-refusal in the no-room file: %r' % r
    print('OK no-room file not refused by the room rule:', (r or 'accepted')[:120])
print('pass')
