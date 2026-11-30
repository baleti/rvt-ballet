"""c1x-rvtmatrix 284a: FamilyInstance rotate by a non-multiple of 90 deg is refused (cached bbox would be the rotated old bbox, not Revit's tight box);
multiples of 90 pass the guard. Pure guard test with a stub editor (no model needed)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
class E:
    def __init__(s, cls): s.c = cls; s.g = s; s.e = s
    def trace(s, eid): return (0, 0, {'class': s.c}, [])
for deg, ok in ((30, False), (89.9, False), (90, True), (-90, True), (180, True), (270.0000000001, True)):
    try: edit._refuse_inexact_bbox_rotate(E('FamilyInstance'), {'eid': 1, 'deg': deg}); got = True
    except edit.EditError: got = False
    assert got == ok, (deg, got)
edit._refuse_inexact_bbox_rotate(E('SWall'), {'eid': 1, 'deg': 30})
os.environ['RVTBALLET_ROTATE_ANY_ANGLE'] = '1'; edit._refuse_inexact_bbox_rotate(E('FamilyInstance'), {'eid': 1, 'deg': 30})
print('OK')
