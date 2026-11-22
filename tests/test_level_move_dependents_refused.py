"""# RVT_TEST_TIMEOUT=3600. c1x-opusmoves 2026-11-22: a Level that elements are placed on is not moved alone. Revit-made Level.Elevation +1
(twin elvl26, Structural 2026 level 329) rewrites 177 other records (walls, floors, instances, curves, room naming it in m_assocLevelId /
m_upToLevelId, plus joined/hosted neighbours); the writer moved only the level planes, so the opt-in level move left them at the old height.
Fails without the _placed_on_level guard (the move of HVAC 2026 L2 9946 is accepted); passes with it (refused, 'placed on').
Local Autodesk sample only; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_LEVELMOVE='1')
F = os.path.expanduser(os.environ.get('LMD_SRC', '~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt'))
EID = int(os.environ.get('LMD_EID', '9946'))
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': EID, 'dz': 1.0})])
except (edit.EditError, NotImplementedError) as x:
    assert 'placed on' in str(x), str(x); print('OK level with placed elements refused:', str(x)[:200]); sys.exit(0)
print('FAIL level %d has elements placed on it but its move was accepted' % EID); sys.exit(1)
