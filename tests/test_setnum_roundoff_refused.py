"""set_num on a rounding setting used to be accepted (c3x-opusjudge 295): Autodesk Structural 2026 family 937123 'Structural Framing Length Roundoff'
0 -> 1/8 in saved with 0 unexpected byte differences, but in the Revit 2026 VM 379 untouched framing elements differ from the control (227 are the
dependents a Revit-made edit also re-rounds): the bare write leaves them stale. Refused by name and by built-in pid (-1150208, named by the reader).
Fails without ROUNDING_NUM in rvtballet/edit.py. Pure validation: no sample file needed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit

V = 0.010416666666666666
for kw in ({'param': 'Structural Framing Length Roundoff'}, {'pid': -1150208}, {'pid': -1150208, 'param': 'Structural Framing Length Roundoff'}):
    try:
        edit.validate_op(dict({'op': 'set_num', 'eid': 937123, 'kind': 'Double', 'value': V}, **kw))
    except edit.EditError as e:
        assert 'rounding setting' in str(e), (kw, e)
        continue
    raise AssertionError('accepted: %r' % (kw,))
edit.validate_op({'op': 'set_num', 'eid': 779482, 'param': 'Cost', 'kind': 'Double', 'value': 12.5})      # control: Cost (judge1 PASS) still accepted
print('OK')
