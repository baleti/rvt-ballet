"""# RVT_TEST_TIMEOUT=3600. c1x-opusmoves 2026-11-22: move a wall together with the window it hosts (opt-in RVTBALLET_ENABLE_WALL_COMOVE=1).
Revit twin opm_hwmv802674 (Facades 2024 wall 802674 +1 ft x): wall GLine/planes +1 and window 802675 + nested generic models 802676-802679 shift only
Trf.m_or by +1; m_hostParam unchanged. Checks: the move is accepted, each hosted Trf.m_or moved by exactly +1 ft x, m_hostParam unchanged,
tools/rvt_stale_dependents.py reports 0. Fails without _move_wall_with_hosted (refused 'hosts'). Local Autodesk sample only; skip when absent."""
import os, sys, struct, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
for k in ('RVTBALLET_MOVE_ANY', 'RVTEDIT_MOVE_WALL_DEPS', 'RVTEDIT_MOVE_WALL_TOUCH'): os.environ.pop(k, None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_WALL_COMOVE'] = '1'
F = os.path.expanduser(os.environ.get('WMH_SRC', '~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt'))
WALL, HOSTED = 802674, (802675, 802676, 802677, 802678, 802679)
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import edit
import re, rvt_stale_dependents as sd
buf = open(F, 'rb').read()
try: out, _ = edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': WALL, 'dx': 1.0})])
except (edit.EditError, NotImplementedError) as x: print('FAIL co-move refused:', str(x)[:300]); sys.exit(1)
d = tempfile.mkdtemp(prefix='wcomove-'); o = os.path.join(d, 'out.rvt'); open(o, 'wb').write(out)
def fields(path):
    R = sd._recs(path); r = {}
    for i in HOSTED:
        f = R[i][1]
        t = re.search(r"'m_or': \[([^\]]+)\]", f); h = re.search(r"'m_hostParam': ([-0-9.e]+)", f)
        r[i] = (tuple(float(x) for x in t.group(1).split(',')), float(h.group(1)) if h else None)
    return r
a, b = fields(F), fields(o); bad = []
for i in HOSTED:
    (t0, h0), (t1, h1) = a[i], b[i]
    if abs(t1[0] - t0[0] - 1.0) > 1e-9 or abs(t1[1] - t0[1]) > 1e-9 or abs(t1[2] - t0[2]) > 1e-9: bad.append('%d Trf %s -> %s' % (i, t0, t1))
    if h0 != h1: bad.append('%d hostParam %s -> %s' % (i, h0, h1))
s = sd.stale(F, o)
if bad or s: print('FAIL', bad, 'stale', s); sys.exit(1)
print('OK wall %d moved with %d hosted (Trf +1 x, hostParam kept, 0 stale); out %s' % (WALL, len(HOSTED), o))
