"""# RVT_TEST_TIMEOUT=2400. Level delete survivor rule D (SunAndShadowSettings.m_idLevel -> -1) equals the Revit-made twin opm_lvldel26_5943
(Construction 2026 template, level 5943, no plan view, deleted through the Revit API in the offline VM): only the level removed, the same 19 survivors
rewritten (4 section ExtentElems by rule A, 15 SunAndShadowSettings by rule D), each equal to Revit's record apart from the header stamp, nothing else
changed. Fails without rule D (survivor SunAndShadowSettings refused: no rule). Local twin only; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
D = os.path.expanduser(os.environ.get('LVLDEL_TWIN', '~/c2x-diff/opm_lvldel26_5943/'))
if not os.path.exists(D + 'base.rte'): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1')
from rvtballet import edit
try: out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 5943})])
except (edit.EditError, NotImplementedError) as x: print('FAIL level delete refused:', str(x)[:300]); sys.exit(1)
o = tempfile.mktemp(suffix='.rte', prefix='lvldel-'); open(o, 'wb').write(out)
import rvtgen, rvt_xcache
REV = {5943}
SURV = {2309, 2346, 2358, 2370, 36770, 36771, 36772, 36773, 63487, 63488} | set(range(73933, 73942))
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
print('OK level 5943 delete == Revit twin: 1 removed, 19 survivors byte-equal (stamp aside), nothing else changed')
