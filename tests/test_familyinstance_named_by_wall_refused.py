"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Facades 2024: FamilyInstance 593207 delete was accepted as 1 id while
SWalls 593193 and 593206 still named it (m_instId, raw-dangling 2). Must be refused now. Local sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
try: edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 593207})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'is still named by wall' in str(e), e
print('OK instance 593207 refused')
