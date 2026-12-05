"""set_num on a family's Section Shape used to be accepted (c3x-opusjudge 308): Autodesk 2024 Construction template family 113465 Section Shape 0 -> 1
saved in place cleanly, but in the Revit 2024 VM 3 untouched FamilySymbols of that family gained structural section parameters (Centroid, Moment of
Inertia, ... None -> 0) and Revit's own edit (twin) differs from the bare write on the family and on those types. Refused by name and by built-in pid
(-1005501). Fails without SCHEMA_NUM in rvtballet/edit.py. Pure validation: no sample file needed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit
for kw in ({'param': 'Section Shape'}, {'pid': -1005501}):
    try: edit.validate_op(dict({'op': 'set_num', 'eid': 113465, 'kind': 'Int', 'value': 1}, **kw))
    except edit.EditError as e:
        assert 'section schema' in str(e), (kw, e); continue
    raise AssertionError('accepted: %r' % (kw,))
edit.validate_op({'op': 'set_num', 'eid': 405, 'param': 'Mullion Family General Shape', 'kind': 'Int', 'value': 1})      # control: judge1 PASS (strict twin) 2024/2026
print('OK')
