"""c4x-rvtdiff 331: a column the Revit API placed ON a grid intersection (synthetic write-lab grids1 2024 + API column, ~/c2x-diff/c4x_colgrid/after.rte) has an EMPTY GridsForColumn
entry but StructAttachInfo parent refs naming the two Grids. Revit VM (c4x_cgmv) rewrote m_oParentRefs/m_interXparam on a +1 ft move; the writer cannot, so membership() must flag it and
the move must be refused. The seed column 301595 (no parent refs) must stay unflagged."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
P = os.path.expanduser('~/c2x-diff/c4x_colgrid/after.rte')
if not os.path.exists(P): print('skip: fixture absent'); sys.exit(0)
m = save.membership(open(P, 'rb').read(), [301601, 301595])
assert any('grid intersection' in w for w in m.get(301601, [])), m
assert 301595 not in m, m
assert save.risky_membership(m, [{'op': 'move', 'eid': 301601}]) == {301601: m[301601]}
print('grid-attached column move guard ok')
