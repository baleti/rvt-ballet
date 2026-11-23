"""# RVT_TEST_TIMEOUT=2400. Level delete with Revit's cascade (opt-in RVTBALLET_DELETE_LEVEL_CASCADE=1, edit._delete_level) equals the Revit-made twin
opm_lvldel26 (Construction 2026 template, level 5855 deleted through the Revit API in the offline VM): the same 10 ids removed, the same 6 survivors
rewritten, each survivor record equal to Revit's apart from the header stamp, and nothing else changed. Fails without _delete_level (refused: Level not
in the delete whitelist). Local twin only; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
D = os.path.expanduser(os.environ.get('LVLDEL_TWIN', '~/c2x-diff/opm_lvldel26/'))
if not os.path.exists(D + 'base.rte'): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1')
from rvtballet import edit
try: out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 5855})])
except (edit.EditError, NotImplementedError) as x: print('FAIL level delete refused:', str(x)[:300]); sys.exit(1)
o = tempfile.mktemp(suffix='.rte', prefix='lvldel-'); open(o, 'wb').write(out)
import rvtgen, rvt_xcache
REV = {5855, 5856, 5858, 5859, 5860, 5861, 11868, 76452, 85449, 90791}; SURV = {2309, 2346, 2358, 2370, 4664, 11872}
bad = []
if set(gone) != REV: bad.append(('removed', sorted(set(gone) ^ REV)))
X = lambda p: {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(p)['recs'].items()}
B, O = X(D + 'base.rte'), X(o)
if set(B) - set(O) != REV or set(O) - set(B): bad.append(('ids', sorted((set(B) - set(O)) ^ REV)[:8], sorted(set(O) - set(B))[:8]))
ch = {i for i in O if i in B and O[i] != B[i]}
if ch != SURV: bad.append(('changed', sorted(ch ^ SURV)[:10]))
gA, gO = rvtgen.Gen(D + 'after.rte'), rvtgen.Gen(o)
for e in SURV:
    a, b = bytes(gA.template(e)['rec']), bytes(gO.template(e)['rec'])
    d = [i for i in range(max(len(a), len(b))) if i >= min(len(a), len(b)) or a[i] != b[i]]
    if [i for i in d if i not in (0, 1, 12, 13, 14, 15, 16)]: bad.append((e, len(a), len(b), d[:8]))
os.remove(o)
if bad: print('FAIL', bad); sys.exit(1)
print('OK level 5855 delete == Revit twin: 10 removed, 6 survivors byte-equal (stamp aside), nothing else changed')
