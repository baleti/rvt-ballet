"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 91: columns (category Columns -2000100 / Structural Columns -2001330) carry an instance
Room Bounding parameter (default Yes) that the writer does not read. Revit recomputes the boundary, area and volume of the rooms a bounding
element touches when it moves or is deleted (same mechanism as q74 walls / q92 floors-roofs, strict VM twin c7x j131); a byte move or
delete leaves them stale (file opens clean, semantically wrong). The room rule (edit._move_roombounding_refuse /
_delete_roombounding_refuse) read only HostObj.m_roomBounding, which a FamilyInstance does not have, so column move/rotate/delete in a
file with rooms passed it. ROOMBOUND_FI_CATS makes it fail closed for columns in files with rooms/spaces.
Fails without the guard (the room rule lets the column through), passes with it (refused, source untouched).
Input: Autodesk 2020 Residential sample (17 rooms) architectural column 202763 (pre-fix: move ACCEPTED by the edit layer, j124/col2.py);
override with RBC_FILE / RBC_EID, skipped when absent. Delete runs with RVTBALLET_ENABLE_DELETE=1 RVTBALLET_DELETE_YEAR_ANY=1 so the opt-in and year gates does not hide the room rule."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_DELETE_ANY', 'RVTBALLET_MOVE_ROOMBOUNDING', 'RVTBALLET_DELETE_ROOMBOUNDING', 'RVTBALLET_ROOMBOUND_WITH_ROOMS'): os.environ.pop(k, None)
from rvtballet import edit
F = os.path.expanduser(os.environ.get('RBC_FILE', '~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt'))
ELEM = int(os.environ.get('RBC_EID', '202763'))


def run(op):
    buf = open(F, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(F, 'rb').read()).hexdigest() == h, 'source changed'
    return r


if not (F and ELEM and os.path.exists(F)): print('skip'); sys.exit(0)
for op in ({'op': 'move', 'eid': ELEM, 'dx': 1.0}, {'op': 'rotate', 'eid': ELEM, 'deg': 90}, {'op': 'delete', 'eid': ELEM}):
    if op['op'] == 'delete': os.environ.update(RVTBALLET_DELETE_YEAR_ANY='1', RVTBALLET_ENABLE_DELETE='1')
    r = run(op)
    assert r and 'may bound rooms' in r, 'ESCAPE: %s of column %d in a file with rooms not refused by the room rule: %r' % (op['op'], ELEM, r)
    print('OK %s refused:' % op['op'], r[:160])
print('pass')
