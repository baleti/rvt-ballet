"""# RVT_TEST_TIMEOUT=1200. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Electrical 2024: SWall 1592530 delete was accepted as that wall alone
while SketchPlanes 1592563 and 1626787 still named it. Must be refused. (Structural wall 585072 is refused for other reasons, walls/dimensions naming it; no positive control.)
Local Autodesk samples; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
C = os.path.expanduser('~/rvt-research/corpus/2024/')
E = C + '44_Snowdon_Towers_Sample_Electrical.rvt'
if not os.path.exists(E): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
try: edit.apply_full(open(E, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 1592530})]); print('FAIL: 1592530 accepted'); sys.exit(1)
except edit.EditError as e: assert 'still named' in str(e), e
print('OK 1592530 refused')
