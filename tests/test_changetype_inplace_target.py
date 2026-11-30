"""c4x-opusyears 194: change_type must refuse a TARGET type that belongs to an in-place family (FamilySymbol.m_ownerInstanceId set), the same guard
set_type_eid has (189). Unreachable on Revit-written files (an in-place family has one symbol), so the target's owner field is simulated on the 2024
Autodesk Structural sample pair 671837 -> 677653. Fails without the guard (accepted). Sample; skipped when absent."""
import os, sys
for k in ('RVTBALLET_CHANGETYPE_RESEARCH', 'RVTBALLET_ENABLE_CHANGETYPE', 'RVTBALLET_CHANGETYPE_JOINED', 'RVTBALLET_CHANGETYPE_DERIVED_INST'): os.environ[k] = '1'
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
D = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(D, n) for n in os.listdir(D) if n.endswith('Sample_Structural.rvt')] if os.path.isdir(D) else []
if not F: print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
_f = edit._field64
def fake(ed, eid, field, *a, **k):
    if eid == 677653 and field == 'FamilySymbol.m_ownerInstanceId': return 671837
    return _f(ed, eid, field, *a, **k)
edit._field64 = fake
try:
    edit.apply_full(open(F[0], 'rb').read(), [edit.validate_op({'op': 'change_type', 'eid': 671837, 'type_eid': 677653})])
    raise SystemExit('FAIL: in-place target accepted')
except edit.EditError as e:
    assert 'in-place family' in str(e), str(e)
    print('OK in-place target refused:', str(e)[:90])
