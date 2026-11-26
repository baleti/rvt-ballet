"""regression (c6x-opusfams, 5. Families 'family type table'): set_type_num Height on HVAC type 28232 was refused by the readback ('untouched parameter
Width changed') because the reader exposes the same stored 8-byte slot under a second plain name (built-in Width positional rule). Revit 2024 (VM judge1,
of_tt24_raw) reads Height 1.5 and Width unchanged on that exact output. The alias rule accepts it; a real collateral change (wrong claimed value,
unchanged output) must still refuse. Autodesk 2024 HVAC sample."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_TYPEPARAM'] = '1'; os.environ['RVTBALLET_TYPEPARAM_REFS'] = '1'      # 015e321 now refuses 28232 at edit time (TopRailType names it); this test only exercises the readback alias rule
d = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(d, n) for n in os.listdir(d) if n.endswith('HVAC.rvt')] if os.path.isdir(d) else []
from rvtballet import edit, save
if not F or not save._import(): print('skip'); sys.exit(0)
sg = save._import(); buf = open(F[0], 'rb').read()
mk = lambda v: edit.validate_op({'op': 'set_type_num', 'eid': 28232, 'param': 'Height', 'value': v})
a = mk(1.5); na = edit.apply_full(buf, [a])[0]
try: save._readback(buf, na, [a])
except sg.VerifyFailed as x: print('FAIL honest Height edit refused:', str(x)[:200]); sys.exit(1)
for label, out, ops in (('wrong value claimed', na, [mk(2.0)]), ('unchanged output', buf, [a])):
    try: save._readback(buf, out, ops); print('FAIL accepted:', label); sys.exit(1)
    except sg.VerifyFailed as x: print('refused', label + ':', str(x)[:110])
print('type num alias slot OK')
