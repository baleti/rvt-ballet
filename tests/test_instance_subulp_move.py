"""regression hunt: sub-resolution FamilyInstance moves (1e-17..5e-10 ft) must be refused at validate (never a silent byte-identical 'edit'); a 1e-3 ft move must change the file and read back. cols2 2024 .rte, column 301563 (Autodesk-derived synthetic)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte'); E = 301563
from rvtballet import edit, save
if not os.path.exists(F) or not save._import(): print('skip'); sys.exit(0)
buf = open(F, 'rb').read()
for d in (1e-17, 1e-12, 5e-10, -0.0):
    for ax in ('dx', 'dy'):
        op = {'op': 'move', 'eid': E, 'dx': 0.0, 'dy': 0.0, 'dz': 0.0}; op[ax] = d
        try: edit.validate_op(op); print('FAIL sub-resolution move accepted', ax, d); sys.exit(1)
        except edit.EditError as x: pass
op = edit.validate_op({'op': 'move', 'eid': E, 'dx': 1e-3, 'dy': 0.0, 'dz': 0.0}); out = edit.apply_full(buf, [op])[0]
if out == buf: print('FAIL 1e-3 ft move left the file unchanged'); sys.exit(1)
save._readback(buf, out, [op]); print('OK')
