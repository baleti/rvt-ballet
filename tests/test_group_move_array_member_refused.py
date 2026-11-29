"""c7x-opusmoves 2026-11-29 (queue 47/48, j98 real-file group move sweep): a model group that is a member of an array (its
GroupMembership.m_groupId points at a Pattern, not an ElementGroupType) must be refused even with RVTBALLET_ENABLE_GROUPMOVE=1:
Revit re-spaces every array member when one moves (twin opm_grpmv840774), which this editor does not reproduce. Before 59d4042 the
refusal was the vague 'group type is not readable'. Autodesk sample Snowdon Towers Structural 2024, group 906358; skips when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_GROUPMOVE='1', RVT_CORE_NOCACHE='1'); os.environ.pop('RVTBALLET_MOVE_ANY', None)
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(S): print('skip: sample absent'); sys.exit(0)
src = open(S, 'rb').read()
try:
    edit.apply_full(src, [edit.validate_op({'op': 'move', 'eid': 906358, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})])
    raise SystemExit('FAIL: array member group move was accepted')
except edit.EditError as x:
    assert 'Pattern' in str(x) and 're-spaces' in str(x), str(x)
    print('refused:', str(x)[:160])
assert open(S, 'rb').read() == src
print('OK')
