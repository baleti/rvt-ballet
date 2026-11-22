"""# RVT_TEST_TIMEOUT=3600. opusmoves 2026-11-22: deleting a wall that hosts instances is refused. Autodesk Facades 2024 wall 802674 hosts
windows 802675.. through InsertableInst.m_hostId; the delete removed [802674] alone and left the windows naming a deleted host (Revit deletes
hosted instances with the wall). Fails without the guard (accepted), passes with it (refused, 'hosts'). Local Autodesk sample only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
F = os.path.expanduser(os.environ.get('WDH_SRC', '~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt'))
EID = int(os.environ.get('WDH_EID', '802674'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
try: out, dl = edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': EID})])
except (edit.EditError, NotImplementedError) as x:
    assert 'hosts' in str(x), str(x); print('OK hosting wall delete refused:', str(x)[:200]); sys.exit(0)
print('FAIL wall %d hosts instances but its delete was accepted (deleted %s)' % (EID, sorted(dl)[:10])); sys.exit(1)
