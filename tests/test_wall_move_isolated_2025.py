"""# RVT_TEST_TIMEOUT=3600. c1x-rvtmove 2026-11-30: the product move path accepts an ISOLATED straight wall on 2025 files (like 2024/2026).
VM evidence (Revit 2025 judge1, readback exact, only the wall differs): Snowdon Facades 2025 wall 802696 +1 ft x (c7x-opusmoves j16, strict twin j94,
chained +0.5+0.5 == +1.0) and writer-added isolated wall 1032723 (10571 elements, 1 allowed id differs). A wall that hosts a window (802674) stays refused
by default in 2025. Fails without the WALL_MOVE_YEARS change ('only Revit-verified on 2024/2026'). Local Autodesk sample; skips when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTEDIT_MOVE_WALL_DEPS', 'RVTBALLET_ENABLE_WALL_COMOVE'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser(os.environ.get('WM25_SRC', '~/rvt-research/corpus/2025/52_Snowdon_Towers_Sample_Facades.rvt'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
out = edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 802696, 'dx': 1.0})])[0]
assert out != buf
try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 802674, 'dx': 1.0})]); print('FAIL hosting wall move accepted'); sys.exit(1)
except edit.EditError as x: assert 'hosts' in str(x) or 'not isolated' in str(x) or 'attached' in str(x) or 'only Revit-verified' in str(x), str(x)
print('OK 2025 isolated wall move accepted, hosting wall refused')
