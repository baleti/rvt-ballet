"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 154: roof + hosted instance co-move is DEFAULT ON for 2024-2026 (q151). The hosted
instance is moved indirectly, so the stored-room guard (edit._room_member_refuse, q98: Revit rewrites a moved instance's m_idRoom, twin
c7firm20) must be asked about it on the DEFAULT path (no env opt-in). No Revit-made co-move base has a panel standing in a room, so the
stored room is SIMULATED: the guard is wrapped to report every element other than the roof as storing its room. Control: unwrapped, the
default co-move is accepted. Wrapped: it must be refused naming the hosted instance, and the input bytes stay unchanged.
Skips when the local twin base (built on an Autodesk template, kept local) is absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMMEMBER'): os.environ.pop(k, None)
from rvtballet import edit
B = os.path.expanduser('~/c2x-diff/c2rfy24/after.rte')
ROOF = 743455
if not os.path.isfile(B): print('skip'); sys.exit(0)
buf = open(B, 'rb').read(); h = hashlib.sha256(buf).hexdigest()


def run():
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': ROOF, 'dx': 1.0})]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(B, 'rb').read()).hexdigest() == h, 'source changed'
    return r


r = run(); assert r is None, 'control: default roof co-move no longer accepted: %r' % r; print('OK control accepted')
asked = []
_orig = edit._room_member_refuse
def _in_room(ed, o, verb):
    if o['eid'] != ROOF:
        asked.append(o['eid']); raise edit.EditError('element %d stores its room/space (room SIMULATED): %s refused' % (o['eid'], verb))
    return _orig(ed, o, verb)
edit._room_member_refuse = _in_room
try: r = run()
finally: edit._room_member_refuse = _orig
assert r and 'stores its room' in r, 'ESCAPE: hosted instance with a stored room co-moved by the default roof move: %r' % r
print('OK refused (hosted %s):' % asked, r[:140]); print('pass')
