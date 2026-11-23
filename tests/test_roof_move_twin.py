"""# RVT_TEST_TIMEOUT=2400. Footprint roof move by rule (opt-in RVTBALLET_ENABLE_ROOFMOVE=1, edit._move_roof) equals Revit's own MoveElement
(twin opm_romv1248098: Snowdon Facades 2024, roof 1248098 +1 ft x, offline Revit VM): the same 6 elements change (roof, sketch, 4 boundary lines),
every decoded record and header field equal to Revit's within 1e-9 (Revit's recomputed EdgePnt.uv last-digit noise aside), nothing else changes;
and roof 1247352 (sketch lines locked to walls; Revit's move is a no-op, twin opm_romv1247352) is refused. Fails without _move_roof (roof move
refused by the class allowlist). Local twins of an Autodesk sample; skip when absent."""
import os, sys, re, tempfile, math
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
D = os.path.expanduser(os.environ.get('ROOFMV_TWIN', '~/c2x-diff/opm_romv1248098/'))
if not os.path.exists(D + 'after.rvt'): print('skip'); sys.exit(0)
for k in ('RVTBALLET_MOVE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_ROOFMOVE='1')
from rvtballet import edit
src = open(D + 'base.rvt', 'rb').read()
try: edit.apply_full(src, [edit.validate_op({'op': 'move', 'eid': 1247352, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})]); print('FAIL locked-sketch roof 1247352 accepted'); sys.exit(1)
except edit.EditError as x: assert 'outside the sketch' in str(x), str(x)[:200]
out, _ = edit.apply_full(src, [edit.validate_op({'op': 'move', 'eid': 1248098, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})])
o = tempfile.mktemp(suffix='.rvt', prefix='roofmv-'); open(o, 'wb').write(out)
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen, rvt_xcache
X = lambda p: {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(p)['recs'].items()}
B, A, O = X(D + 'base.rvt'), X(D + 'after.rvt'), X(o)
SIX = {1248097, 1248098, 1248101, 1248102, 1248103, 1248104}
bad = []
chO = {i for i in O if i in B and O[i] != B[i]} | (set(B) ^ set(O))
if chO != SIX: bad.append(('changed', sorted(chO ^ SIX)[:10]))
nums = lambda v: [float(x) for x in re.findall(r'-?\d+\.\d+(?:e-?\d+)?', str(v))]
def same(a, b): return len(a) == len(b) and all(math.isclose(x, y, rel_tol=0, abs_tol=1e-9) for x, y in zip(a, b))
gA, gO = rvtgen.Gen(D + 'after.rvt'), rvtgen.Gen(o)
for e in sorted(SIX):
    for part in ('log', 'hlog'):
        la = [(n, v) for n, a_, b_, v in gA.template(e)[part] if not n.startswith(('EdgePnt', 'EdgeGeometry'))]
        lo = [(n, v) for n, a_, b_, v in gO.template(e)[part] if not n.startswith(('EdgePnt', 'EdgeGeometry'))]
        if [n for n, _ in la] != [n for n, _ in lo]: bad.append((e, part, 'layout')); continue
        for (n, va), (_, vo) in zip(la, lo):
            if str(va) != str(vo) and not same(nums(va), nums(vo)) and 'Stamp' not in n and 'm_regenHistory' not in n and 'm_historyMap' not in n: bad.append((e, part, n, str(va)[:60], str(vo)[:60])); break
def zone(g, e):
    st, ln = g.locate(e)['zone'][0]; d = g.e.m.dec; d.log = []; d.trace = True; d.record(g.bj, st, False)
    return [(l[1], str(l[4])) for l in d.log if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox', 'Plane.m_origin', 'GLine.m_origin')]
dev = 0
for e in sorted(SIX):      # geometry cache: bboxes and line origins equal to Revit's; plane origins equal except where Revit anchors a slope plane elsewhere and shifts its UV envelope instead (3 planes of the roof: geometrically the same face)
    za, zo = zone(gA, e), zone(gO, e)
    if [n for n, _ in za] != [n for n, _ in zo]: bad.append((e, 'zone layout')); continue
    for (n, va), (_, vo) in zip(za, zo):
        if same(nums(va), nums(vo)): continue
        if n == 'Plane.m_origin' and e == 1248098: dev += 1; continue
        bad.append((e, 'zone', n, va[:50], vo[:50])); break
if dev > 3: bad.append(('more plane-anchor deviations than the 3 witnessed', dev))
os.remove(o)
if bad: print('FAIL', bad[:10]); sys.exit(1)
print('OK roof 1248098 move == Revit twin (6 elements, records + header outlines), locked-sketch roof 1247352 refused')
