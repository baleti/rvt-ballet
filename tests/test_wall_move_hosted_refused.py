"""# RVT_TEST_TIMEOUT=3600. c1x-opusmoves 2026-11-22: a wall that HOSTS an instance is not isolated. Facades 2024 wall 802674 hosts window 802675 (+ generic models)
through InsertableInst.m_hostId only (its header deletion list does not name them), so rvtedit's dependents() found nothing and the product path moved the wall alone,
leaving the window off its host. Fails without the _hosted_on check (the move is accepted); passes with it (refused with 'hosts').
Local Autodesk sample only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTEDIT_MOVE_WALL_DEPS', 'RVTEDIT_MOVE_WALL_TOUCH'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser(os.environ.get('WMH_SRC', '~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt'))
EID = int(os.environ.get('WMH_EID', '802674'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': EID, 'dx': 1.0})])
except (edit.EditError, NotImplementedError) as x:
    assert 'hosts' in str(x), str(x); print('OK wall hosting instances refused:', str(x)[:200]); sys.exit(0)
print('FAIL wall %d hosts instances but its move was accepted' % EID); sys.exit(1)
