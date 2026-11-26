"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Facades 2024: DBDrawing 3652 delete was accepted as 2 ids while
DBViewProject 3651 still named it (raw-dangling 1). Must be refused now. Local sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
try: edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 3652})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'still name this drawing' in str(e) or 'viewport' in str(e), e
print('OK drawing 3652 refused')
