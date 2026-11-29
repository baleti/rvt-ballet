"""# RVT_TEST_TIMEOUT=3600. c3x-opusmoves 2026-11-22: the product move path accepts an ISOLATED straight wall (no joins, embeds, constraints, join tweaks, lock;
no hosted/cutting dependents; no wall within 1 ft of the swept box) on 2024/2026 files, and refuses a joined wall with 'not isolated'.
VM evidence for the class: Facades 2024 vendor sample wall 802667 +1 ft x, Revit 2024 full readback (location and bbox +1, only the wall differs of 5619).
Fails without the change: the class allowlist refused every SWall move. Local Autodesk sample only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTEDIT_MOVE_WALL_DEPS', 'RVTEDIT_MOVE_WALL_TOUCH'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser(os.environ.get('WMI_SRC', '~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt'))
ISO = int(os.environ.get('WMI_ISO', '802696')); JOINED = int(os.environ.get('WMI_JOINED', '593194'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': JOINED, 'dx': 1.0})]); print('FAIL joined wall move accepted', JOINED); sys.exit(1)
except (edit.EditError, NotImplementedError) as x: assert 'not isolated' in str(x) or 'attached' in str(x), str(x)      # joined wall: older 'not isolated' or the attached-element guard that now fires first; print('joined refused:', str(x)[:160])
out = edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': ISO, 'dx': 1.0})])[0]
assert out != buf
print('OK isolated wall move accepted, joined wall refused')
