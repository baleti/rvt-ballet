"""# RVT_TEST_TIMEOUT=2400. Level delete on a 4-byte-id file (Revit 2023 Construction template, Autodesk, level 5943): refused without
RVTBALLET_PRE2024_OPS=1 (nothing changed); with it, the cascade removes only the level and rewrites the 4 section ExtentElems (rule A, 4-byte pair id)
and the 15 SunAndShadowSettings (rule D, m_idLevel -> 4-byte -1). Fails before the width-aware rules (every 4-byte level was refused). Skip when absent."""
import os, sys, struct
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2023/68_Construction-DefaultMetric.rte')
if not os.path.exists(F): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY', 'RVTBALLET_PRE2024_OPS'): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1')
from rvtballet import edit
src = open(F, 'rb').read(); op = [edit.validate_op({'op': 'delete', 'eid': 5943})]
try: edit.apply_full(src, op); print('FAIL accepted without RVTBALLET_PRE2024_OPS'); sys.exit(1)
except edit.EditError as x: assert 'PRE2024_OPS' in str(x), x
os.environ['RVTBALLET_PRE2024_OPS'] = '1'
try: out, gone = edit.apply_full(src, op)
except (edit.EditError, NotImplementedError) as x: print('FAIL refused:', str(x)[:300]); sys.exit(1)
import tempfile, rvt_xcache, rvtgen
o = tempfile.mktemp(suffix='.rte', prefix='lvldel4-'); open(o, 'wb').write(out)
X = lambda p: {int(k[0]): (k[1], str(r.get('fields'))) for k, r in rvt_xcache.get_x(p)['recs'].items()}
B, O = X(F), X(o); ch = {i for i in O if i in B and O[i] != B[i]}; bad = []
if sorted(gone) != [5943] or set(B) - set(O) != {5943}: bad.append(('removed', gone))
cl = sorted(B[i][0] for i in ch)
if cl.count('ExtentElem') != 4 or cl.count('SunAndShadowSettings') != 15 or len(cl) != 19: bad.append(('changed', cl))
g = rvtgen.Gen(o)
for i in ch:
    if B[i][0] != 'SunAndShadowSettings': continue
    T = g.template(i); f = [(a, b) for n, a, b, v in T['log'] if n == 'SunAndShadowSettings.m_idLevel']
    if len(f) != 1 or f[0][1] - f[0][0] != 4 or bytes(T['rec'])[f[0][0]:f[0][1]] != struct.pack('<i', -1): bad.append(('sun', i, f))
os.remove(o)
if bad: print('FAIL', bad); sys.exit(1)
print('OK 2023 level 5943 delete: refused without PRE2024_OPS; with it 1 removed, 4 ExtentElem + 15 SunAndShadowSettings rewritten with 4-byte ids')
