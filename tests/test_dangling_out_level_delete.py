"""# RVT_TEST_TIMEOUT=2400. tools/rvt_dangling_out.py separates the known pair on the Construction 2026 template: deleting level 5855 ALONE
(RVTBALLET_DELETE_ANY override) leaves survivors naming it (dangling > 0), the Revit-cascade level delete (RVTBALLET_DELETE_LEVEL_CASCADE=1,
VM-judged PASS opm_lvldel26_edit) leaves none. Local Autodesk template; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_YEAR_ANY='1')
from rvtballet import edit
import rvt_dangling_out as D
b = open(F, 'rb').read(); res = {}
for name, env in (('alone', {'RVTBALLET_DELETE_ANY': '1'}), ('cascade', {'RVTBALLET_DELETE_LEVEL_CASCADE': '1'})):
    for k in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_DELETE_LEVEL_CASCADE'): os.environ.pop(k, None)
    os.environ.update(env)
    try: out, gone = edit.apply_full(b, [edit.validate_op({'op': 'delete', 'eid': 5855})])
    except edit.EditError as x:      # c2x-opusmoves 2026-11-27: since _dangling_net the delete-alone is refused before it can dangle (safer); count it as refused
        res[name] = ('refused', str(x)[:120]); continue
    o = tempfile.mktemp(suffix='.rte', prefix='dang-'); open(o, 'wb').write(out)
    try: res[name] = (len(gone), len(D.new_dangling(F, o)))
    finally: os.remove(o)
print(res)
alone_ok = res['alone'][0] == 'refused' or res['alone'][1] > 0      # refused by _dangling_net, or (older editor) accepted and caught by rvt_dangling_out
if not (alone_ok and res['cascade'][0] != 'refused' and res['cascade'][1] == 0): print('FAIL'); sys.exit(1)
print('OK dangling check: delete-alone %s, cascade 0 new dangling' % ('refused by the editor' if res['alone'][0] == 'refused' else '%d new dangling' % res['alone'][1]))
