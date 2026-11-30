"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 98: a FamilyInstance stores the room/space it stands in (FamInstDesignPropertyManager.m_idRoom /
m_idSpace). Revit VM twin c7firm20 (Autodesk 2020 Residential, FI 152547 moved by Revit onto room 159925's location point): Revit rewrote the
stored m_idRoom 159931 -> 159925 (API FamilyInstance.Room too). A byte move only shifts the origin and leaves the old room: room schedules and
the instance's Room value go stale while the file opens clean. Fix: edit._room_member_refuse refuses move/rotate of an instance whose stored
room or space id names an element. Fails without the fix (move accepted), passes with it (refused, source untouched). Skipped when the
sample is absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_MOVE_ROOMMEMBER', 'RVTBALLET_MOVE_ROOMBOUNDING'): os.environ.pop(k, None)
from rvtballet import edit
F = os.path.expanduser(os.environ.get('RM_FILE', '~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt'))
ELEM = int(os.environ.get('RM_EID', '152547'))
if not os.path.exists(F): print('skip'); sys.exit(0)
buf = open(F, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
for op in ({'op': 'move', 'eid': ELEM, 'dx': 17.1, 'dy': 7.6}, {'op': 'rotate', 'eid': ELEM, 'deg': 90}):
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(F, 'rb').read()).hexdigest() == h, 'source changed'
    assert r and 'stores its room' in r, 'ESCAPE: %s of FI %d with a stored room accepted or refused for another reason: %r' % (op['op'], ELEM, r)
    print('OK %s refused:' % op['op'], r[:150])
print('pass')
