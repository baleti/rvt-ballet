"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Electrical 2024: deleting BrowserOrganization 51116 was accepted
and left ViewSheetSet 1723796 naming it (dangling); 51115 (unreferenced) is a clean 1-id delete. BrowserOrganization is in IN_USE_GUARD_CLASSES now:
51116 must be refused, 51115 accepted. Local Autodesk sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/44_Snowdon_Towers_Sample_Electrical.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
b = open(F, 'rb').read()
try: edit.apply_full(b, [edit.validate_op({'op': 'delete', 'eid': 51116})]); print('FAIL: 51116 accepted'); sys.exit(1)
except edit.EditError as e: assert 'still referenced' in str(e), e
out, gone = edit.apply_full(b, [edit.validate_op({'op': 'delete', 'eid': 51115})])
if len(gone) != 1: print('FAIL: 51115 removed', len(gone)); sys.exit(1)
print('OK 51116 refused, 51115 accepted')
