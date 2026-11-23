"""# RVT_TEST_TIMEOUT=2400. c1x-opusmoves 2026-11-23 (defense in depth, no live case on the samples): the wall co-move must refuse when another record
(tag, dimension, constraint) names one of the hosted doors/windows, since that record would keep the old position. The Facades 2024 sample has no
such record for wall 802674, so the test injects one through edit._refs_to and checks the refusal; without injection the co-move is accepted."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.pop('RVTBALLET_MOVE_ANY', None); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_WALL_COMOVE='1')
F = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
b = open(F, 'rb').read(); real = edit._refs_to
edit._refs_to = lambda ed, ids, ex: [(999999, 'IndependentTag')] if 802675 in ids else real(ed, ids, ex)
try:
    edit.apply_full(b, [edit.validate_op({'op': 'move', 'eid': 802674, 'dx': 1.0})]); print('FAIL co-move accepted with a tagged window'); sys.exit(1)
except edit.EditError as x: assert 'named by other records' in str(x), str(x)
edit._refs_to = real
edit.apply_full(b, [edit.validate_op({'op': 'move', 'eid': 802674, 'dx': 1.0})])
print('OK co-move refused when a hosted window is referenced, accepted otherwise')
