"""# RVT_TEST_TIMEOUT=900. ESCAPE found by tools/rvt_dangling_raw.py on Autodesk Snowdon Electrical 2024: Floor 1484949 delete took DBViewPlan 1391061
in its owned set (8 ids) while Viewer/SunAndShadowSettings/Viewport/SketchGrid still named it (34 dangling). Must be refused now. Local sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/44_Snowdon_Towers_Sample_Electrical.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
B = open(F, 'rb').read()
try: edit.apply_full(B, [edit.validate_op({'op': 'delete', 'eid': 1484949})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: print('OK floor 1484949 refused by default:', str(e)[:100])
os.environ['RVTBALLET_DELETE_ROOMBOUNDING'] = '1'      # c2x-opusmoves 2026-12-03: the room-bounding guard (80 rooms/spaces) now refuses first; bypass it to keep testing the view rule
try: edit.apply_full(B, [edit.validate_op({'op': 'delete', 'eid': 1484949})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'view(s)' in str(e), e
print('OK floor 1484949 refused by the view rule')
