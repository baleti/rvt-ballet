#!/usr/bin/env python3
"""rfa_set_width_param.py IN.rfa OUT.rfa DIMENSION_ID VALUE : LAB/EXPERIMENT (c6x-opusfams 2026-12-03, item 116, PATTERNS OPUS-FAMS 43).
Set a family length parameter through its WIDTH label: a labelled dimension between two VERTICAL reference planes (x normal: width, y normal: depth) where the driven (newer) plane
carries no geometry and no other dimension (Revit 2024 twins wdp1 a->b / b->bc / a->c). Revit's patch: Family parameter value, the family's
VarSketch guess caches (label-tool rule), the driven plane's origin x, and the dimension's point / value / midpoint copies. Refused: any other
shape (offset base plane, a plane referenced by another dimension or alignment: Revit moves the chain, twin wdp2), other years. Writes OUT only."""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rvtballet import segedit as SE
import rfa_set_label_param as LP, rfa_set_extrusion_end as EXT, rfa_set_driving_param as DP
YEARS = {'2024'}
# slot maps per plane normal axis a (0 = x normal: width twins wdp1; 1 = y normal: depth twins wdy1): the axis component sits at +8a in each 24-byte point
def maps(a):
    return ({('Plane.m_origin', 8 * a): 2},
            {('Dimension.m_refPnts', 28 + 8 * a): 1, ('WitnessRefInfo.m_oldRefSegEnds', 8 * a): 1, ('WitnessRefInfo.m_oldRefSegEnds', 24 + 8 * a): 1},
            {('DimSegInfo.m_lockedValue', 0): 1, ('DimSegValue.m_value', 0): 1},
            {('DimSegInfo.m_origin', 8 * a): 1})
def same_ok(fo, a):      # copies of the value Revit leaves alone: off-axis components of 24-byte points and reference lengths
    f, o = fo; return f == 'WitnessRefInfo.m_refLength' or (f in ('Plane.m_origin', 'Plane.m_xVec', 'Dimension.m_refPnts', 'WitnessRefInfo.m_oldRefSegEnds', 'DimSegInfo.m_origin', 'Dimension.m_oldOrigin', 'GLine.m_origin') and (o - (4 if f == 'Dimension.m_refPnts' else 0)) % 24 != 8 * a)
def slots(s, i, q, log, value, want, name, a, strict=True):
    rec = s.J.get(i, q - i); hit = {}; other = []
    for k in range(len(rec) - 7):
        if not abs(struct.unpack_from('<d', rec, k)[0] - value) < LP.TOL: continue
        fo = LP.inner(i, log, k)
        if fo in want: hit.setdefault(fo, []).append(k)
        else: other.append((k, fo))
    got = {fo: len(v) for fo, v in hit.items()}
    if got != want: raise SE.Refused('%s: value %r at %s, measured layout %s' % (name, value, got, want))
    bad = [x for x in other if strict and not same_ok(x[1], a)]
    if bad: raise SE.Refused('%s holds %r outside the measured fields: %s' % (name, value, bad[:4]))
    return sorted(k for v in hit.values() for k in v)
def xs(s, e, a):
    i, r, log, q = s.trace(e); return [struct.unpack('<d', s.J.get(l[2] + 8 * a, 8))[0] for l in log if l[1] == 'Plane.m_origin' and l[3] - l[2] == 24]
def main(a):
    try: src, dst, did, new = a[0], a[1], int(a[2]), float(a[3])
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    if os.path.exists(dst): print('refused: output exists'); return 2
    try:
        yr = str(SE.file_version(src))
        if yr not in YEARS: raise SE.Refused('Revit year %s: width label edits measured on Revit %s only' % (yr, '/'.join(sorted(YEARS))))
        if not new > LP.TOL: raise SE.Refused('width must be positive')
        s = SE.Session(src); EXT.prime_id_occurrences(s)
        if LP.cls(s, did) != 'LinearDimString': raise SE.Refused('element %d is %s, not a LinearDimString' % (did, LP.cls(s, did)))
        di, dr, dlog, dq = s.trace(did)
        pids = LP.field_ids(s, dlog, 'DimSegInfo.m_paramId')
        if pids and all(x < 0 for x in pids): raise SE.Refused('dimension %d is not labelled: nothing to edit' % did)
        if len(pids) != 1 or pids[0] < 0: raise SE.Refused('dimension %d carries %s labels (need exactly one family parameter)' % (did, pids))
        pid = pids[0]; refs = sorted(set(LP.field_ids(s, dlog, 'GeomRef.m_elemId')))
        od = sorted(e for e in LP.owners(s, pid) - {did} if LP.cls(s, e) == 'LinearDimString')
        if od: raise SE.Refused('parameter %d also labels dimension(s) %s: Revit drives them all, this edit would move one plane only' % (pid, od[:5]))
        if len(refs) != 2 or any(LP.cls(s, e) != 'RefPlane' for e in refs): raise SE.Refused('dimension references %s: need exactly two RefPlanes' % refs)
        ax = set()
        for e in refs:
            g = LP.plane_geo(s, e)
            k = [j for j in (0, 1) if g is not None and abs(abs(g[0][j]) - 1) <= LP.TOL]
            if len(k) != 1: raise SE.Refused('plane %d is not vertical with an x or y normal (measured shapes only)' % e)
            ax.add(k[0])
        if len(ax) != 1: raise SE.Refused('the two planes have different normals')
        a = ax.pop(); PLANE_X, DIM_X, DIM_VAL, DIM_MID = maps(a)
        B, P = refs; xb, xp = xs(s, B, a), xs(s, P, a)
        if len(set(xb)) != 1 or len(set(xp)) != 1: raise SE.Refused('plane origin copies disagree: %s %s' % (xb, xp))
        xb, xp = xb[0], xp[0]
        if xb != 0 and os.environ.get('RFA_WIDTH_OFFSET') != '1': raise SE.Refused('base plane %d at %r on its axis: offset base not enabled (RFA_WIDTH_OFFSET=1, item 117: exact arithmetic, Revit stores 2-ulp solver noise)' % (B, xb))
        if abs(xp - xb) < LP.TOL: raise SE.Refused('driven plane %d coincides with the base' % P)
        if abs(xp) < 1e-6: raise SE.Refused('driven plane %d lies at the origin: its coordinate cannot be told apart from zero fields' % P)
        sg = 1.0 if xp > xb else -1.0      # Revit moves the newer plane on whichever side it lies (twins wdn1: newer plane on the negative side; wdr1: the newer plane is the one the label was drawn from)
        own = LP.owners(s, P) - {did}
        oth = sorted(e for e in own if LP.cls(s, e) != 'Family'); chain = None
        if oth:
            # one-step dimension chain (Revit 2024 twin wdp2): an UNLABELLED dimension D2 from the driven plane to a bare plane Q keeps its length,
            # so Revit translates Q by the same delta and shifts every axis copy in D2. Anything else: refused.
            if len(oth) != 1 or LP.cls(s, oth[0]) != 'LinearDimString': raise SE.Refused('driven plane %d is also referenced by %s: only one unlabelled dimension to a bare plane is reproduced (twin wdp2)' % (P, [(e, LP.cls(s, e)) for e in oth][:5]))
            D2 = oth[0]; d2i, d2r, d2log, d2q = s.trace(D2)
            if any(x >= 0 for x in LP.field_ids(s, d2log, 'DimSegInfo.m_paramId')): raise SE.Refused('dimension %d on the driven plane is labelled: not reproduced' % D2)
            r2 = sorted(set(LP.field_ids(s, d2log, 'GeomRef.m_elemId')))
            if len(r2) != 2 or P not in r2 or B in r2: raise SE.Refused('dimension %d references %s (need the driven plane and one other plane)' % (D2, r2))
            Q = [e for e in r2 if e != P][0]
            gq = LP.plane_geo(s, Q) if LP.cls(s, Q) == 'RefPlane' else None
            if gq is None or abs(abs(gq[0][a]) - 1) > LP.TOL: raise SE.Refused('plane %d at the end of the chain is not a plane parallel to the driven one' % Q)
            if {LP.cls(s, e) for e in LP.owners(s, Q) - {D2}} - {'Family'}: raise SE.Refused('plane %d at the end of the chain is referenced by more than the chain dimension: not reproduced' % Q)
            xq = xs(s, Q, a)
            if len(set(xq)) != 1 or abs(xq[0]) < 1e-6: raise SE.Refused('plane %d coordinate copies disagree or lie at the origin' % Q)
            chain = (D2, d2i, d2r, d2log, d2q, Q, xq[0])
        old = abs(xp - xb)      # the dimension value; base at 0 on the positive side: the driven plane coordinate itself
        if abs(old - new) < 1e-12: raise SE.Refused('new value equals the current one')
        fams = DP.family_ids(src); cand = []
        for f in fams:
            sl = DP.type_value_slots(s, f, struct.pack(s.ctx.IDF, pid), yr=yr)
            if sl is not None: cand.append((f, sl))
        if len(cand) != 1: raise SE.Refused('%d Family records hold a type table for parameter %d' % (len(cand), pid))
        fid, (hits, mirror) = cand[0]; fi, fr, flog, fq = s.trace(fid); frec = s.J.get(fi, fq - fi)
        if any(abs(struct.unpack_from('<d', frec, k)[0] - old) > (1e-12 if xb == 0 else LP.TOL) for k in hits): raise SE.Refused('label value differs from the plane distance %r' % old)
        pi, pr, plog, pq = s.trace(P)
        ps = slots(s, pi, pq, plog, xp, PLANE_X, 'plane', a)
        # the value copies and the point copies hold the same number when the base is at 0: one scan, split by field
        rp = [l for l in dlog if l[1] == 'Dimension.m_refPnts']
        if len(rp) != 1: raise SE.Refused('dimension holds %d reference point lists (measured: 1)' % len(rp))
        hp = [o for o in (4 + 8 * a, 28 + 8 * a) if abs(struct.unpack('<d', s.J.get(rp[0][2] + o, 8))[0] - xp) < LP.TOL]
        if len(hp) != 1: raise SE.Refused('dimension reference points do not hold the driven plane once (%s)' % hp)
        DIM_X = {('Dimension.m_refPnts', hp[0]): 1, **{k: v for k, v in DIM_X.items() if k[0] != 'Dimension.m_refPnts'}}      # driven point first (wdn1) or second (wdp1/wdo1)
        if xb == 0 and sg > 0: allk = slots(s, di, dq, dlog, old, {**DIM_X, **DIM_VAL}, 'dimension', a); vk = []
        else: allk = slots(s, di, dq, dlog, xp, DIM_X, 'dimension points', a); vk = slots(s, di, dq, dlog, old, DIM_VAL, 'dimension value', a)      # offset base (twin wdo1): points hold the plane coordinate, values the distance
        dm = slots(s, di, dq, dlog, xb + sg * old / 2, DIM_MID, 'dimension midpoint', a, strict=False)      # the midpoint may equal unrelated constants (-1.0 sentinels, twin wdn1): only its own slot counts
        cw = []
        if chain:
            D2, d2i, d2r, d2log, d2q, Q, xqv = chain; dl = sg * (new - old)      # translation of the driven plane
            qi, qr, qlog, qq = s.trace(Q); qs = slots(s, qi, qq, qlog, xqv, PLANE_X, 'chain plane', a)
            vals = {xp: xp + dl, xqv: xqv + dl, (xp + xqv) / 2: (xp + xqv) / 2 + dl}
            F2 = ('Dimension.m_refPnts', 'DimSegInfo.m_origin', 'Dimension.m_oldOrigin', 'WitnessRefInfo.m_oldRefSegEnds', 'GLine.m_origin')
            rec2 = s.J.get(d2i, d2q - d2i); e2 = []
            for l in d2log:
                if l[1] not in F2: continue
                o0 = 4 if l[1] == 'Dimension.m_refPnts' else 0
                for k in range(l[2] - d2i + o0 + 8 * a, l[3] - d2i - 7, 24):
                    v = struct.unpack_from('<d', rec2, k)[0]
                    hit = [t for t in vals if abs(v - t) < LP.TOL]
                    if not hit: raise SE.Refused('chain dimension %d: %s holds %r on the axis (measured: the two plane coordinates or their midpoint)' % (D2, l[1], v))
                    e2.append((d2i + k, 8, struct.pack('<d', vals[hit[0]])))
            want = {'Dimension.m_refPnts': 2, 'DimSegInfo.m_origin': 1, 'Dimension.m_oldOrigin': 1, 'WitnessRefInfo.m_oldRefSegEnds': 4, 'GLine.m_origin': 1}
            got = {}
            for l in d2log:
                if l[1] in want: got[l[1]] = got.get(l[1], 0) + len(range(l[2] - d2i + (4 if l[1] == 'Dimension.m_refPnts' else 0) + 8 * a, l[3] - d2i - 7, 24))
            if got != want: raise SE.Refused('chain dimension %d layout %s not as measured %s' % (D2, got, want))
            cw = [(qi, qq, qr, [(qi + k, 8, struct.pack('<d', xqv + dl)) for k in qs], 'chain plane'), (d2i, d2q, d2r, e2, 'chain dimension')]
        sk = LP.sketch_edits(s, fid)
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', new)) for k in sorted({*hits, *mirror})], 'width parameter value')
        s._modify(pi, pq, pr, [(pi + k, 8, struct.pack('<d', xb + sg * new)) for k in ps], 'plane coordinate')
        s._modify(di, dq, dr, [(di + k, 8, struct.pack('<d', (xb + sg * new) if (xb or sg < 0) else new)) for k in allk] + [(di + k, 8, struct.pack('<d', new)) for k in vk] + [(di + k, 8, struct.pack('<d', xb + sg * new / 2)) for k in dm], 'dimension')
        for e, i_, q_, r_, ed in sk: s._modify(i_, q_, r_, ed, 'solver guess cache')
        for i_, q_, r_, ed, nm in cw: s._modify(i_, q_, r_, ed, nm)
        s.write(dst, mode=DP.wmode(yr))
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: %s: %s' % (type(e).__name__, str(e)[:120])); return 2
    print('ok: width parameter %d -> %r: plane %d, dimension %d, Family %d, %d sketches -> %s' % (pid, new, P, did, fid, len(sk), dst)); return 0
if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
