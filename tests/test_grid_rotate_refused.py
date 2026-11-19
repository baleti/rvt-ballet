"""regression (c2x-rvtmove 2026-11-19): a Grid ROTATE must be refused. Revit-made witness (Autodesk HVAC 2024 sample, grid 1363058 rotated 30 deg about its curve midpoint, ~/c2x-diff/mvgrdrot2): Revit does not just rotate
Plane.m_origin/m_xVec/m_yVec, it re-derives the plane frame (xVec Z -> horizontal reversed line direction, yVec -> Z), moves the origin to a point that is not the rotated origin and rewrites Envelope.m_corners x2
with a different u extent (193.0 -> 124.6 ft), none of which our record carries the inputs for (the curve endpoints are not stored). A naive rotate would write an inconsistent datum record."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LEVELMOVE'] = '1'
F = os.path.expanduser('~/c3x-rvtmatrix-work/keep/42_Snowdon_Towers_Sample_HVAC_FamilyInstance.rvt'); E = 1363058
from rvtballet import edit, save
if not os.path.exists(F) or not save._import(): print('skip'); sys.exit(0)
buf = open(F, 'rb').read()
for deg in (30.0, 90.0, 180.0):
    try:
        op = edit.validate_op({'op': 'rotate', 'eid': E, 'deg': deg}); out = edit.apply_full(buf, [op])[0]
        print('FAIL grid rotate accepted', deg, 'changed' if out != buf else 'unchanged'); sys.exit(1)
    except (edit.EditError, NotImplementedError, KeyError, ValueError) as x: print('refused', deg, ':', str(x)[:80])
print('OK')
