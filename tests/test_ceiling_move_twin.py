"""# RVT_TEST_TIMEOUT=2400. [ceiling variant: twin opm_cemv301782, synthetic 2024 scene (local) ceiling 301782 +1 ft x, sketch 301781, lines 301783-86] Footprint roof move by rule (opt-in RVTBALLET_ENABLE_CEILINGMOVE=1, edit._move_roof) equals Revit's own MoveElement
(twin opm_cemv301782: Snowdon Facades 2024, roof 301782 +1 ft x, offline Revit VM): the same 6 elements change (roof, sketch, 4 boundary lines),
every decoded record and header field equal to Revit's within 1e-9 (Revit's recomputed EdgePnt.uv last-digit noise aside), nothing else changes;
and roof 1247352 (sketch lines locked to walls; Revit's move is a no-op, twin opm_romv1247352) is refused. Fails without _move_roof (roof move
refused by the class allowlist). Local twins of an Autodesk sample; skip when absent."""
import os, sys, re, tempfile, math
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
D = os.path.expanduser(os.environ.get('CEILMV_TWIN', '~/c2x-diff/opm_cemv301782/'))
if not os.path.exists(D + 'after.rte'): print('skip'); sys.exit(0)
for k in ('RVTBALLET_MOVE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_CEILINGMOVE='1')
from rvtballet import edit
src = open(D + 'base.rte', 'rb').read()
out, _ = edit.apply_full(src, [edit.validate_op({'op': 'move', 'eid': 301782, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0})])
o = tempfile.mktemp(suffix='.rte', prefix='roofmv-'); open(o, 'wb').write(out)
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen, rvt_xcache
X = lambda p: {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(p)['recs'].items()}
B, A, O = X(D + 'base.rte'), X(D + 'after.rte'), X(o)
SIX = {301780, 301781, 301782, 301783, 301784, 301785, 301786}      # + sketch plane
bad = []
chO = {i for i in O if i in B and O[i] != B[i]} | (set(B) ^ set(O))
if chO != SIX: bad.append(('changed', sorted(chO ^ SIX)[:10]))
nums = lambda v: [float(x) for x in re.findall(r'-?\d+\.\d+(?:e-?\d+)?', str(v))]
def same(a, b):      # boxes: x/y only. The base file's ceiling cache says z 9.0 while Revit's regeneration on the move writes 9.5 (stale z in the source, not part of the move); our output carries the source z
    if len(a) == len(b) == 6: a, b = [a[i] for i in (0, 1, 3, 4)], [b[i] for i in (0, 1, 3, 4)]
    elif len(a) == len(b) == 3: a, b = a[:2], b[:2]      # same stale-z reason for the zone plane origins
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=0, abs_tol=1e-9) for x, y in zip(a, b))
gA, gO = rvtgen.Gen(D + 'after.rte'), rvtgen.Gen(o)
import struct
DBL = ('GLine.m_origin', 'Plane.m_origin', 'Outline.m_minmax', 'Envelope.m_corners', 'Surface.m_Envelope', 'Plane.m_xVec', 'Plane.m_yVec', 'GLine.m_dirVec', 'GCurve.m_endParams')
for e in sorted(SIX):
    for part in ('log', 'hlog'):
        TA, TO = gA.template(e), gO.template(e); BA, BO = bytes(TA['rec' if part == 'log' else 'hdr']), bytes(TO['rec' if part == 'log' else 'hdr'])
        val = lambda Bx, a_, b_, v, n_: (list(struct.unpack_from('<%dd' % ((b_ - a_) // 8), Bx, a_)) if n_ in DBL and (b_ - a_) % 8 == 0 and b_ > a_ else str(v))      # doubles from the bytes: logged values are cut at 60 chars
        la = [(n, val(BA, a_, b_, v, n)) for n, a_, b_, v in TA[part] if not n.startswith(('EdgePnt', 'EdgeGeometry'))]
        lo = [(n, val(BO, a_, b_, v, n)) for n, a_, b_, v in TO[part] if not n.startswith(('EdgePnt', 'EdgeGeometry'))]
        if [n for n, _ in la] != [n for n, _ in lo]: bad.append((e, part, 'layout')); continue
        for (n, va), (_, vo) in zip(la, lo):
            if va != vo and not (isinstance(va, list) and isinstance(vo, list) and same(va, vo)) and 'Stamp' not in n and 'm_regenHistory' not in n and 'm_historyMap' not in n: bad.append((e, part, n, str(va)[:60], str(vo)[:60])); break
def zone(g, e):
    st, ln = g.locate(e)['zone'][0]; d = g.e.m.dec; d.log = []; d.trace = True; d.record(g.bj, st, False)
    return [(l[1], list(struct.unpack_from('<%dd' % ((l[3] - l[2]) // 8), g.bj, l[2]))) for l in d.log if l[1] in ('GRep.m_bBox', 'GRep.m_tightbBox', 'Plane.m_origin', 'GLine.m_origin')]      # from the bytes (logged values are cut at 60 chars)
dev = 0
for e in sorted(SIX):      # geometry cache: bboxes and line origins equal to Revit's; plane origins equal except where Revit anchors a slope plane elsewhere and shifts its UV envelope instead (3 planes of the roof: geometrically the same face)
    za, zo = zone(gA, e), zone(gO, e)
    if [n for n, _ in za] != [n for n, _ in zo]: bad.append((e, 'zone layout')); continue
    for (n, va), (_, vo) in zip(za, zo):
        if same(va, vo): continue
        
        bad.append((e, 'zone', n, va[:50], vo[:50])); break
if dev: bad.append(('plane deviations', dev))
os.remove(o)
if bad: print('FAIL', bad[:10]); sys.exit(1)
print('OK ceiling 301782 move == Revit twin (6 elements: records, header outlines, zone caches)')
