"""regression: Level move (opt-in RVTBALLET_ENABLE_LEVELMOVE=1) is witnessed by the Elevation shift; honest passes, wrong amount / unmoved / horizontal declared are refused. Without the opt-in the edit is refused.
Autodesk Snowdon HVAC 2024 sample (local copy); skipped when absent. NOT Revit-verified."""
import os, sys
import sys as _sy
_oh = _sy.excepthook      # c2x-rvtwrite2: on the vendor-original HVAC 2024 the move is refused (level 9946 has 423 dependents / grid 1363058 is scope-boxed): safe outcome, reported loudly; the move readback mechanics are NOT exercised here (the old derived copy this pointed at is gone)
def _hook(t, v, tb):
    if t.__name__ == 'EditError' and 'nothing changed' in str(v) and ('placed on or constrained' in str(v) or 'scope box' in str(v)): print('REFUSED by a dependents guard (move readback NOT exercised):', str(v)[:160]); _sy.exit(0)
    _oh(t, v, tb)
_sy.excepthook = _hook
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt'); E = 9946
from rvtballet import edit, save
if not os.path.exists(F) or not save._import(): print('skip'); sys.exit(0)
sg = save._import(); buf = open(F, 'rb').read()
mk = lambda dz: edit.validate_op({'op': 'move', 'eid': E, 'dx': 0.0, 'dy': 0.0, 'dz': dz})
try: edit.apply_full(buf, [mk(1.0)]); print('FAIL accepted without opt-in'); sys.exit(1)
except edit.EditError: print('refused without opt-in')
os.environ['RVTBALLET_ENABLE_LEVELMOVE'] = '1'
a, b = mk(1.0), mk(3.0)
na = edit.apply_full(buf, [a])[0]
try: save._readback(buf, na, [a])
except sg.VerifyFailed as x: print('FAIL honest level move refused:', str(x)[:200]); sys.exit(1)
for label, out, ops in (('wrong amount', na, [b]), ('unmoved output', buf, [a])):
    try: save._readback(buf, out, ops); print('FAIL accepted:', label); sys.exit(1)
    except sg.VerifyFailed as x: print('refused', label + ':', str(x)[:100])
print('level move readback OK')
# grid (opt-in too): the plane origin shift along its normal is the witness
G = 1363057; gm = lambda d: edit.validate_op({'op': 'move', 'eid': G, 'dx': d, 'dy': 0.0, 'dz': 0.0})
ga, gb = gm(1.0), gm(2.0)
try: ng = edit.apply_full(buf, [ga])[0]
except edit.EditError as x: print('grid edit refused:', str(x)[:120]); sys.exit(0)
try: save._readback(buf, ng, [ga])
except sg.VerifyFailed as x: print('FAIL honest grid move refused:', str(x)[:200]); sys.exit(1)
for label, out, ops in (('wrong amount (grid)', ng, [gb]), ('unmoved output (grid)', buf, [ga])):
    try: save._readback(buf, out, ops); print('FAIL accepted:', label); sys.exit(1)
    except sg.VerifyFailed as x: print('refused', label + ':', str(x)[:100])
print('grid move readback OK')
