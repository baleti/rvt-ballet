"""set_type_num value 0 is refused (Revit 2024 rejected the Slot Width=0.0 output, 0.2/0.001 open clean)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_ENABLE_TYPEPARAM'] = '1'; os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit
for v in (0, 0.0, -0.0):
    try: edit.validate_op({'op': 'set_type_num', 'eid': 1, 'pid': 5, 'value': v})
    except edit.EditError as e: assert 'zero' in str(e), e
    else: raise SystemExit('zero accepted')
assert edit.validate_op({'op': 'set_type_num', 'eid': 1, 'pid': 5, 'value': 0.001})['value'] == 0.001
print('ok')
