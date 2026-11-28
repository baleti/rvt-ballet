"""c3x-opusjudge 2026-11-28: moving/rotating a hosted insert (door/window in a wall) on its own is refused. Strict VM twin (Autodesk Facades 2024,
window 802675 +0.5 ft): Revit recomputes the host wall 802674 (Volume 22.523 -> 22.797, Area 27.03 -> 27.36), our output kept the old opening.
Fails without the guard (accepted). Sample; skipped when absent."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_MOVE_HOSTED_INSERT', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for _l in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(_l))
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
buf = open(F, 'rb').read()
for op in ({'op': 'move', 'eid': 802675, 'dx': 0.5, 'dy': 0.0, 'dz': 0.0}, {'op': 'rotate', 'eid': 802675, 'deg': 10.0}):
    try:
        edit.apply_full(buf, [edit.validate_op(op)]); raise SystemExit('FAIL: %s of hosted window 802675 accepted' % op['op'])
    except edit.EditError as e:
        assert 'hosted by' in str(e) or op['op'] == 'rotate', str(e)
        print('refused', op['op'], ':', str(e)[:100])
print('OK hosted insert move/rotate refused')
