"""# RVT_TEST_TIMEOUT=3600. Save gate witness for roof/floor moves (opt-in RVTBALLET_ENABLE_ROOFMOVE): save._readback accepts the rule output of
Autodesk Facades 2024 roof 1248098 +1 ft x (header outline and zone-cache bbox shift by exactly the request; the product SAVE AS output is
byte-identical to the file Revit 2024 judged PASS in VM j23b, sha 70099c65e982) and refuses the same bytes declared as a +2 ft move. Before
the witness the gate refused every roof move ('no readable displacement witness'). Autodesk sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
S = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_ROOFMOVE='1')
from rvtballet import edit, save
src = open(S, 'rb').read(); op = lambda dx: [edit.validate_op({'op': 'move', 'eid': 1248098, 'dx': dx, 'dy': 0.0, 'dz': 0.0})]
nb, _ = edit.apply_full(src, op(1.0))
assert sorted(edit.MOVE_EXTRA) == [1248096, 1248097, 1248101, 1248102, 1248103, 1248104, 1248258, 1248259, 1248260], edit.MOVE_EXTRA      # sketch plane, sketch, lines, sketch dimensions
save._readback(src, nb, op(1.0))
try: save._readback(src, nb, op(2.0)); print('FAIL a +2 ft declaration of a +1 ft roof move was accepted'); sys.exit(1)
except Exception as e: assert 'did not shift' in str(e) or 'not the requested' in str(e), str(e)[:200]
print('OK roof move witness: +1 accepted, mis-declared +2 refused')
