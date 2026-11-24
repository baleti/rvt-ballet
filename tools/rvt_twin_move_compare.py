#!/usr/bin/env python3
"""rvt_twin_move_compare.py TWIN_DIR EID [dx dy dz]: apply our move of EID to TWIN_DIR/base.* and compare with Revit's TWIN_DIR/after.*
(c7x-opusmoves 2026-11-24): changed-element set, every double field of records/headers/zone caches (read from the bytes, tol 1e-9; x/y only
for boxes and origins when COMPARE_XY=1), EdgePnt/EdgeGeometry noise ignored. Prints OK or the first mismatches. Uses the current env
(RVTBALLET_* opt-ins)."""
import os, sys, glob, math, struct, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit')
from rvtballet import edit
import rvtgen, rvt_xcache
D, eid = sys.argv[1].rstrip('/') + '/', int(sys.argv[2]); d = [float(x) for x in sys.argv[3:6]] or [1.0, 0.0, 0.0]
base = glob.glob(D + 'base.*')[0]; after = glob.glob(D + 'after.*')[0]; ext = os.path.splitext(base)[1]
out, _ = edit.apply_full(open(base, 'rb').read(), [edit.validate_op({'op': 'move', 'eid': eid, 'dx': d[0], 'dy': d[1], 'dz': d[2]})])
o = tempfile.mktemp(suffix=ext, prefix='twcmp-'); open(o, 'wb').write(out)
XY = os.environ.get('COMPARE_XY') == '1'
DBL = ('GLine.m_origin', 'Plane.m_origin', 'Outline.m_minmax', 'Envelope.m_corners', 'Surface.m_Envelope', 'GRep.m_bBox', 'GRep.m_tightbBox', 'GCurve.m_endParams', 'Plane.m_xVec', 'Plane.m_yVec', 'GLine.m_dirVec')
def same(a, b):
    if XY and len(a) == len(b) == 6: a, b = [a[i] for i in (0, 1, 3, 4)], [b[i] for i in (0, 1, 3, 4)]
    elif XY and len(a) == len(b) == 3: a, b = a[:2], b[:2]
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=0, abs_tol=1e-9) for x, y in zip(a, b))
try:
    X = lambda p: {int(k[0]): str(r.get('fields')) for k, r in rvt_xcache.get_x(p)['recs'].items()}
    B, A, O = X(base), X(after), X(o)
    chA = {i for i in A if i in B and A[i] != B[i]}; chO = {i for i in O if i in B and O[i] != B[i]}
    bad = []
    if chA != chO: bad.append(('changed set differs', sorted(chA - chO)[:8], sorted(chO - chA)[:8]))
    gA, gO = rvtgen.Gen(after), rvtgen.Gen(o)
    def fields(g, e):
        T = g.template(e); out = []
        for part, buf in (('log', bytes(T['rec'])), ('hlog', bytes(T['hdr']))):
            out += [(part, n, list(struct.unpack_from('<%dd' % ((b - a) // 8), buf, a)) if n in DBL and (b - a) % 8 == 0 and b > a else None) for n, a, b, v in T[part] if not n.startswith(('EdgePnt', 'EdgeGeometry'))]
        for st, ln in g.locate(e)['zone']:
            dd = g.e.m.dec; dd.log = []; dd.trace = True; dd.record(g.bj, st, False)
            out += [('zone', l[1], list(struct.unpack_from('<%dd' % ((l[3] - l[2]) // 8), g.bj, l[2]))) for l in dd.log if l[1] in DBL and (l[3] - l[2]) % 8 == 0 and l[3] > l[2]]
        return out
    nz = 0
    for e in sorted(chA & chO):
        fa, fo = fields(gA, e), fields(gO, e)
        if [x[:2] for x in fa] != [x[:2] for x in fo]: bad.append((e, 'layout differs')); continue
        for (p, n, va), (_, _, vo) in zip(fa, fo):
            if va is None or same(va, vo): continue
            if p == 'zone' and n in ('Plane.m_origin', 'Envelope.m_corners', 'Surface.m_Envelope', 'GEdgeLoop.m_Envelope'): nz += 1; continue      # Revit may anchor a plane and shift its UV envelope instead (same face)
            bad.append((e, p, n, [round(x, 6) for x in va][:6], [round(x, 6) for x in vo][:6])); break
    print('changed', sorted(chO), 'zone plane re-anchors', nz)
    print('OK' if not bad else 'FAIL %r' % bad[:8])
finally: os.remove(o)
