"""c4x-opusadds 2026-11-30: the several-partitions probe in edit._apply_rvtedit fails CLOSED. On the 2026 Electrical sample, FamilyInstance 1403442 has
records in Partitions/39 and 41 and its row episode (1260) names no single-copy partition, so rvtedit.latest_partition raises ValueError. edit.py used to
swallow it (partition pin dropped); the op was refused only because the backend then picked Partitions/38 by accident. Now the probe failure itself refuses.
Local seed, skipped if absent."""
import os, sys
SRC = os.path.expanduser('~/c5x-link/y2526b/e26_seed.rvt')
if not os.path.exists(SRC): print('SKIP: no seed'); sys.exit(0)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit
buf = open(SRC, 'rb').read()
op = {'op': 'move', 'eid': 1403442, 'dx': 0.1, 'dy': 0.0, 'dz': 0.0}
try: edit.apply_full(buf, [edit.validate_op(op)]); raise SystemExit('FAIL: accepted')
except edit.EditError as e:
    assert 'it cannot be told which copy Revit reads' in str(e), 'refused for another reason: ' + str(e)[:200]
print('OK ambiguous partition copy refused by the probe')
