"""# RVT_TEST_TIMEOUT=2400. c1x-opusmoves 2026-11-23: a vertical (dz) move of a wall was accepted without Revit evidence: the writer shifted GLine and
the face planes in z while the wall's Base Offset parameter kept its old value (Facades 2024 isolated wall 802696). Refused until a Revit twin
decides the rule. Fails without the guard (accepted), passes with it (refused 'vertical'); a horizontal move of the same wall is still accepted.
Local Autodesk sample only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_WALL_MOVE_DZ'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
b = open(F, 'rb').read()
try:
    edit.apply_full(b, [edit.validate_op({'op': 'move', 'eid': 802696, 'dx': 0, 'dy': 0, 'dz': 1.0})]); print('FAIL vertical wall move accepted'); sys.exit(1)
except edit.EditError as x: assert 'vertical' in str(x), str(x)
edit.apply_full(b, [edit.validate_op({'op': 'move', 'eid': 802696, 'dx': 1.0})])
print('OK vertical wall move refused, horizontal still accepted')
