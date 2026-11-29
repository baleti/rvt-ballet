"""regression: a Grid move so small that the stored double does not change (dy 1e-17) used to pass validation and the 1e-6 ft gate tolerance while the file stayed byte-identical; now refused at validate_op (< 1e-9 ft), a 1e-3 ft move still works. synthetic house3 2024 base (local), opt-in flag on; skipped when absent. NOT Revit-verified."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LEVELMOVE'] = '1'
# c7x-opusmoves 2026-11-29: every HVAC 2024 grid is now refused (scope box 1363081 and CopyWatch refs), so the positive half uses the ref-free
# unscoped grid 301559 of the synthetic house3 2024 base (same control as test_grid_move_dependents_refused.py; dx is along its normal)
F = os.path.expanduser(os.environ.get('GMD_SRC', '~/c2x-diff/grid_mv/base.rte')); E = 301559
from rvtballet import edit, save
if not os.path.exists(F) or not save._import(): print('skip'); sys.exit(0)
sg = save._import(); buf = open(F, 'rb').read()
for dy in (1e-17, 1e-12, 5e-10):
    try: edit.validate_op({'op': 'move', 'eid': E, 'dx': 0.0, 'dy': dy, 'dz': 0.0}); print('FAIL sub-resolution move accepted', dy); sys.exit(1)
    except edit.EditError as x: print('refused', dy, ':', str(x)[:70])
op = edit.validate_op({'op': 'move', 'eid': E, 'dx': 1e-3, 'dy': 0.0, 'dz': 0.0}); out = edit.apply_full(buf, [op])[0]
if out == buf: print('FAIL 1e-3 ft move left the file unchanged'); sys.exit(1)
save._readback(buf, out, [op]); print('OK')
