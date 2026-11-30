"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 96: a room-bounding Revit link (RvtLinkInstance.m_isRoomBounding = 1) bounds the host
file's rooms/spaces with its walls; Revit recomputes them when the link moves, a byte move of the link leaves them stale (opens clean,
semantically wrong). RvtLinkInstance is in MOVE_VM_VERIFIED, and the room rule did not look at links. The guard refuses a move/rotate of a
link whose flag is 1 (or unreadable) in a file with rooms/spaces; non-bounding links (Autodesk HVAC 2024: all 6 have 0) stay accepted.
Input: local Revit 2024 twin c7lrb24a = Autodesk HVAC 2024 sample + link type 'Room Bounding' = Yes on link 1363938
(tools/rvt_diff_vm.py linkroombound); skipped when absent (RBL_DIR). Control: the original sample, same link, still accepted."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMBOUNDING', 'RVTBALLET_ROOMBOUND_WITH_ROOMS'): os.environ.pop(k, None)
from rvtballet import edit
D = os.path.expanduser(os.environ.get('RBL_DIR', '~/c2x-diff/c7lrb24a'))
F = os.path.join(D, 'after.rvt')
CTRL = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
LINK = int(os.environ.get('RBL_EID', '1363938'))


def run(f, op):
    buf = open(f, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h, 'source changed'
    return r


if not os.path.exists(F): print('skip'); sys.exit(0)
r = run(F, {'op': 'move', 'eid': LINK, 'dx': 1.0})
assert r and 'room-bounding' in r, 'ESCAPE: move of room-bounding link %d in a file with spaces not refused: %r' % (LINK, r)
print('OK refused:', r[:160])
if os.path.exists(CTRL):
    r = run(CTRL, {'op': 'move', 'eid': LINK, 'dx': 1.0})
    assert r is None or 'room-bounding' not in r, 'over-refusal of a non-bounding link: %r' % r
    print('OK non-bounding link not refused by the room rule:', (r or 'accepted')[:120])
print('pass')
