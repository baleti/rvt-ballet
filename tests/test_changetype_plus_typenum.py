"""c1x-rvttype: two type-level ops in ONE save must either both apply (readback ok, untouched elements unchanged) or refuse; never a half-applied file. change_type(1379181 -> sibling 1530089) + set_type_num(1379030 'Slot Width') on the Autodesk 2024 HVAC sample."""
import os, sys
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
os.environ['RVTBALLET_TEST_ALLOW_DERIVED_TYPE'] = '1'      # these tests exercise save/readback machinery with derived sibling 1530089; Revit itself rejects that swap (see test_changetype_derived_symbol.py)
os.environ['RVTBALLET_CHANGETYPE_DERIVED_INST'] = '1'; os.environ['RVTBALLET_CHANGETYPE_JOINED'] = '1'      # same machinery pair (also joined-guard bypass): 1379181 draws from derived 1530089; the derived-instance guard (test_changetype_derived_instance_refused.py) would refuse it
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_TYPEPARAM'] = '1'; os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'; os.environ['RVTBALLET_CHANGETYPE_HOSTED'] = '1'      # c6x-rvtwrite 126: keep testing the type-swap + type-number combination on the hosted instance
d = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(d, n) for n in os.listdir(d) if n.endswith('HVAC.rvt')] if os.path.isdir(d) else []
from rvtballet import edit, save
if not F or not save._import(): print('skip'); sys.exit(0)
buf = open(F[0], 'rb').read()
ops = [edit.validate_op({'op': 'change_type', 'eid': 1379181, 'type_eid': 1530089}), edit.validate_op({'op': 'set_type_num', 'eid': 1379030, 'param': 'Slot Width', 'value': 0.25})]
try:
    out = edit.apply_full(buf, ops)[0]
except edit.EditError as x:
    print('refused cleanly:', str(x)[:100]); sys.exit(0)
assert out != buf
save._readback(buf, out, ops)      # raises if either change is missing or anything else differs
print('ok: both ops applied in one save, readback matches')
