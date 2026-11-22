"""c2x-rvtwrite item 44: deleting HVAC 2024 sheet 1363532 through the edit layer (no save, no gate) removes exactly the 18 ids Revit's own Delete removed (Revit 2024 pair, c3x-rvtdel). The generic cascade gave 49 (annotations and groups owned by other views) and missed schedule view 1542773. Skips when the sample is absent."""
import os, sys
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.append(os.path.expanduser(p))
S = os.path.expanduser('~/c3x-tmp-port5/hvac2024.rvt')
if not os.path.exists(S): print('skip'); sys.exit(0)
from rvtballet import edit
import rvtedit
REVIT = {1363532, 1363533, 1363534, 1363535, 1363536, 1363537, 1411507, 1421763, 1421764, 1542773, 1542774, 1542775, 1542776, 1542777, 1542853, 1542854, 1542855, 1542856}
ed = rvtedit.Edit(S); ed._deleted_ids = []
ids = set(edit._delete(ed, 1363532))
assert ids == REVIT, ('missing', sorted(REVIT - ids), 'extra', sorted(ids - REVIT))
print('OK', len(ids))
