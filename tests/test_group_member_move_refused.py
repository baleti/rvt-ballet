"""# RVT_TEST_TIMEOUT=2400. c1x-opusmoves 2026-11-23: edit.apply_full accepted moving Facades 2024 element 837843, a member of group 840774
(GroupMembership.m_groupId); Revit allows that only in group edit mode (all instances change). The product save already refused it (save.membership
'group 840774'); this is the edit-layer guard. Fails without _grp_refuse (accepted), passes with it (move and rotate refused); a non-member
(isolated wall 802696) still moves. Local Autodesk sample; skip when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.pop('RVTBALLET_MOVE_ANY', None); os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
b = open(F, 'rb').read()
for o in ({'op': 'move', 'eid': 837843, 'dx': 1.0}, {'op': 'rotate', 'eid': 837843, 'deg': 10.0}):
    try: edit.apply_full(b, [edit.validate_op(o)]); print('FAIL group member %s accepted' % o['op']); sys.exit(1)
    except edit.EditError as x: assert 'member of group' in str(x), str(x)
edit.apply_full(b, [edit.validate_op({'op': 'move', 'eid': 802696, 'dx': 1.0})])
print('OK group member move/rotate refused, non-member still moves')
