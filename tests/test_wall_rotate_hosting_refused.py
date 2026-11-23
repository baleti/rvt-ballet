"""# RVT_TEST_TIMEOUT=2400. c1x-opusmoves 2026-11-23: the opt-in isolated-wall rotate (RVTBALLET_ENABLE_WALLROTATE=1) accepted Facades 2024 wall 802674,
which hosts window 802675 + 4 nested generic models through InsertableInst.m_hostId only; they would stay at their old position. Fails without the
_hosted_on guard in the rotate branch (accepted), passes with it (refused 'hosts'); the isolated wall 802696 still rotates. Local sample; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.pop('RVTBALLET_MOVE_ANY', None); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_WALLROTATE='1')
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
b = open(F, 'rb').read()
try:
    edit.apply_full(b, [edit.validate_op({'op': 'rotate', 'eid': 802674, 'deg': 10.0})]); print('FAIL hosting wall rotate accepted'); sys.exit(1)
except edit.EditError as x: assert 'hosts' in str(x), str(x)
edit.apply_full(b, [edit.validate_op({'op': 'rotate', 'eid': 802696, 'deg': 10.0})])
print('OK hosting wall rotate refused, isolated wall still rotates')
