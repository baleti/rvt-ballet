"""# RVT_TEST_TIMEOUT=1200. Level delete on Revit 2021/2022 files is refused even with RVTBALLET_PRE2024_OPS=1 (nothing changed): Revit VM j20/j20r on
the Autodesk Construction 2021/2022 templates gave CorruptModelException (2021 level 5943) and open hangs (2021 5877, 5 timeouts on the same bytes;
2022 5877/5913) for outputs that passed every offline check (vcheck, survivor parents, dangling refs, terminator rule). 2023 stays accepted
(5/5 VM PASS). Fails before the year guard (accepted). Autodesk samples; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
C = os.path.expanduser('~/rvt-research/corpus/')
FS = [C + '2021/62_Construction-DefaultMetric.rte', C + '2022/65_Construction-DefaultMetric.rte']
if not all(os.path.exists(f) for f in FS): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_LEVEL_DELETE_ANY_4B'): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1')
from rvtballet import edit
for f in FS:
    src = open(f, 'rb').read()
    try: edit.apply_full(src, [edit.validate_op({'op': 'delete', 'eid': 5877})]); print('FAIL accepted', f[-40:]); sys.exit(1)
    except edit.EditError as x: assert 'failed in the Revit VM' in str(x), str(x)[:200]
    assert open(f, 'rb').read() == src
print('OK 2021/2022 level delete refused (source unchanged)')
