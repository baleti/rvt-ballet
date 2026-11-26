"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Site 2024: DBViewPlan 32 delete was accepted as 15 ids while
ExtentElem 32241/1241705 and SunAnnotationElem 153047/1241707 still named removed ids (raw-dangling 4). Must be refused now; a TextNote delete (no referrers) stays accepted. Local sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/47_Snowdon_Towers_Sample_Site.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
try: edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 32})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'still name elements' in str(e), e
print('OK viewplan 32 refused')
