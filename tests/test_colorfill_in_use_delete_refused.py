"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Site 2024: ColorFillSchema 131669 delete was accepted as 1 id while
DBViewPlan 1350457 still named it (raw-dangling 1). Must be refused now; the unreferenced ColorFillSchema 131668 of the Facades sample stays a clean 1-id delete. Local samples; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
D = os.path.expanduser('~/rvt-research/corpus/2024/')
F, G = D + '47_Snowdon_Towers_Sample_Site.rvt', D + '46_Snowdon_Towers_Sample_Facades.rvt'
if not (os.path.exists(F) and os.path.exists(G)): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
try: edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 131669})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'still referenced' in str(e), e
nb, ids = edit.apply_full(open(G, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 131668})]); assert list(ids) == [131668], ids
print('OK colorfill 131669 refused, unreferenced 131668 deleted')
