"""c1x-rvtdel 2026-11-30 (queue 190/192): type/settings classes that only an experiment sweep (RVTBALLET_DELETE_ANY) could delete must
be refused by the default delete gate. VM judge1 (Revit 2024) on Construction 2024 BuildingPadType 388: Revit's own API refuses to delete it
('ElementId cannot be deleted'), so no Revit-made twin exists and the screen 'opens' PASS is no evidence. Autodesk sample .rte; skips when absent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVT_CORE_NOCACHE='1')
os.environ.pop('RVTBALLET_DELETE_ANY', None)
from rvtballet import edit
S = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(S): print('skip: sample absent'); sys.exit(0)
src = open(S, 'rb').read()
for eid in (388, 141021, 141024, 298010, 104103, 1738):
    try:
        edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': eid})])
    except edit.EditError as x:
        assert 'delete is only enabled' in str(x) or 'exactly once' in str(x), str(x)
        print(eid, 'refused:', str(x)[:100]); continue
    raise SystemExit('FAIL: type delete %d accepted by the default gate (ESCAPE)' % eid)
print('OK')
