"""# RVT_TEST_TIMEOUT=2400. Level delete rule F (energy ground plane): deleting the level that EnergyDataSettings.m_groundPlane names re-points it to
the LOWEST remaining Level id, record field and header m_deletion alike (Revit 2026 twins in the offline VM, Construction 2026 template: opm_lvldel26_355
355 -> 2607; opm_gp26_5877 ground plane set to 5877, then 5877 deleted -> 355, ruling out 'next level up' and 'next below'). Checks against twin
opm_lvldel26_355: same removed ids, same changed survivors, every survivor record and header equal to Revit's apart from the stamp, and no survivor
names a removed id. Fails without rule F (level 355 refused: ground plane). Local twin only; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
D = os.path.expanduser(os.environ.get('LVLDEL355_TWIN', '~/c2x-diff/opm_lvldel26_355/'))
if not os.path.exists(D + 'after.rte'): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ORPHANS='1', RVTBALLET_LEVEL_DELETE_GROUNDPLANE='1')      # rule F is research-only: VM j22 one untouched element differs
from rvtballet import edit
try: out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 355})])
except (edit.EditError, NotImplementedError) as x: print('FAIL level 355 delete refused:', str(x)[:300]); sys.exit(1)
o = tempfile.mktemp(suffix='.rte', prefix='lvl355-'); open(o, 'wb').write(out)
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen, rvt_xcache, rvt_survivor_parents as SP
X = lambda p: {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(p)['recs'].items()}
B, A, O = X(D + 'base.rte'), X(D + 'after.rte'), X(o)
bad = []
rev = set(B) - set(A)
if set(gone) != rev: bad.append(('removed differs from Revit', sorted(set(gone) ^ rev)[:10]))
chA = {i for i in A if i in B and A[i] != B[i]}; chO = {i for i in O if i in B and O[i] != B[i]}
if chA != chO: bad.append(('changed survivors differ', sorted(chA ^ chO)[:10]))
gA, gO = rvtgen.Gen(D + 'after.rte'), rvtgen.Gen(o)
import struct
def hk(g, e):
    """header parent lists (byte-parsed) + flags. Revit also appends regen-history entries (ElementRegenHistory, current episode) to view 2608
    whose underlay it cleared: in-session regeneration bookkeeping, not written by the rules; the VM judge decides whether it matters."""
    T = g.template(e); h = bytes(T['hdr']); out = {}
    for n, o_, e_, v in T['hlog']:
        if n == 'ElementHeader.m_abFlags4Bytes': out[n] = h[o_:e_].hex()
        elif n.startswith('ElementParents.') and e_ - o_ >= 4:
            c = struct.unpack_from('<I', h, o_)[0]
            if e_ - o_ == 4 + c * g.W: out[n] = [int.from_bytes(h[o_ + 4 + j * g.W:o_ + 4 + (j + 1) * g.W], 'little', signed=True) for j in range(c)]
    return out
for e in sorted(chA & chO):
    a, b = bytes(gA.template(e)['rec']), bytes(gO.template(e)['rec'])
    d = [i for i in range(max(len(a), len(b))) if i >= min(len(a), len(b)) or a[i] != b[i]]
    if [i for i in d if i not in (0, 1, 12, 13, 14, 15, 16)]: bad.append((e, 'record', len(a), len(b), d[:8]))
    if hk(gA, e) != hk(gO, e): bad.append((e, 'header parents/flags differ from Revit', hk(gA, e), hk(gO, e)))
if 85321 not in chO: bad.append(('EnergyDataSettings 85321 not rewritten',))
left = SP.check(D + 'base.rte', o)[1]
if left: bad.append(('survivors still naming removed ids', left[:4]))
os.remove(o)
if bad: print('FAIL', bad[:12]); sys.exit(1)
print('OK level 355 delete == Revit twin: %d removed, %d survivors equal (stamp aside), ground plane -> 2607' % (len(gone), len(chO)))
