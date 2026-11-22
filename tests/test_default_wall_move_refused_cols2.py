"""regression (item 86): under the DEFAULT policy (no RVTBALLET_MOVE_ANY / RVTEDIT_MOVE_WALL_DEPS) every SWall move in the 2024 cols2 scene is refused at edit time. Multi-move outputs that contained wall moves did not open in Revit 2024 (InsufficientResources, control opens); this keeps them unproducible."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTEDIT_MOVE_WALL_DEPS'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
from rvtballet import edit
if not os.path.exists(F): print('skip'); sys.exit(0)
buf = open(F, 'rb').read()
for e in (301553, 301554, 301555, 301556, 301557):
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': e, 'dx': 1.0})]); print('FAIL wall move accepted', e); sys.exit(1)
    except edit.EditError as x: assert 'no Revit-verified implementation' in str(x) or 'not isolated' in str(x) or 'only Revit-verified on' in str(x), str(x)      # c3x-opusmoves: isolated walls became movable; these scene walls are joined
print('default policy refuses all 5 cols2 wall moves OK')
