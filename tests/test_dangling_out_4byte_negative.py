"""# RVT_TEST_TIMEOUT=2400. tools/rvt_dangling_out.py must not report 4-byte negative ids (Revit 2020-2023 store ids in 4 bytes; -4 reads as 4294967292)
as dangling element references. Autodesk Construction 2023 template, level 355 deleted with Revit's cascade (rule D sets 13 view-owned
SunAndShadowSettings' m_designOptionId to -4): 14 false 'dangling' hits before the fix, 0 after. Skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
F = os.path.expanduser('~/rvt-research/corpus/2023/68_Construction-DefaultMetric.rte')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.pop('RVTBALLET_DELETE_ANY', None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1', RVTBALLET_DELETE_ORPHANS='1', RVTBALLET_LEVEL_DELETE_GROUNDPLANE='1')
from rvtballet import edit
import rvt_dangling_out as DO
out, gone = edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 355})])
o = tempfile.mktemp(suffix='.rte', prefix='dang4-'); open(o, 'wb').write(out)
try: r = DO.new_dangling(F, o)
finally: os.remove(o)
assert not r, r[:5]
print('OK 2023 level 355 delete: 0 new dangling references (4-byte -4 not taken for an id)')
