"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 98b: the stored-room guard (edit._room_member_refuse, q98: Revit rewrites a moved instance's
m_idRoom, twin c7firm20) must also cover instances moved INDIRECTLY: group members (_move_group), doors/windows co-moved with their wall
(_move_wall_with_hosted) and skylights co-moved with their roof (_comove_guard). No corpus file has a 2024+ group whose members store a room,
so the stored room is SIMULATED: on the Revit-made 2024 twin base c7grpmv24c (group 301789 of FamilyInstances 301563 + 301564, our move of it
is VM PASS j95) the guard is wrapped to report member 301563 as standing in a room. Without the q98b wiring the group move is accepted (the
guard is never asked); with it the move is refused. The unwrapped run stays accepted (control). Skipped when the twin base is absent."""
import os, sys, glob, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1', RVTBALLET_ENABLE_GROUPMOVE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMMEMBER'): os.environ.pop(k, None)
from rvtballet import edit
B = glob.glob(os.path.expanduser('~/c2x-diff/c7grpmv24c/base.*'))
GROUP, MEMBER = 301789, 301563
if not B: print('skip'); sys.exit(0)
buf = open(B[0], 'rb').read(); h = hashlib.sha256(buf).hexdigest()


def run():
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': GROUP, 'dx': 1.0})]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(B[0], 'rb').read()).hexdigest() == h, 'source changed'
    return r


r = run(); assert r is None, 'control group move no longer accepted: %r' % r; print('OK control accepted')
_orig = edit._room_member_refuse
def _member_in_room(ed, o, verb):
    if o['eid'] == MEMBER: raise edit.EditError('element %d stores its room/space (room SIMULATED): %s refused' % (MEMBER, verb))
    return _orig(ed, o, verb)
edit._room_member_refuse = _member_in_room
r = run()
assert r and 'stores its room' in r, 'ESCAPE: group member with a stored room moved by the group move without the room guard: %r' % r
print('OK refused:', r[:140]); print('pass')
