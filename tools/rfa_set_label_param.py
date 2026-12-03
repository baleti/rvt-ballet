#!/usr/bin/env python3
"""rfa_set_label_param.py IN.rfa OUT.rfa DIM_EID NEW_VALUE   (LAB TOOL, not wired into any product path)

Sets the family parameter that LABELS a linear dimension, the way Revit's FamilyManager.Set does when the dimension drives a reference plane and an
extrusion face is locked to that plane (c6x-opusfams 2026-12-02 items 56/66-68, Revit 2024 twins ld_a -> ld_b / ld_c / ld_bc). Revit changes exactly:
  Family record: the type value (current FamilyParams + FamilyTypeTable.m_pairs[m_idx] + blank-named mirror; rfa_set_driving_param.type_value_slots);
  RefPlane: Plane.m_origin copies of the plane height;
  Alignment (plane <-> extrusion face): reference points, segment info, old origin, witness refs, line origin;
  LinearDimString: reference points, segment info (incl. the segment midpoint), witness refs;
  ExtrusionElem: the end-offset edit of rfa_set_extrusion_end (Z item, header, R, Z state byte);
  every VarSketch of this family: solver guess cache inserted (28 bytes, empty) or the use count of its LAST guess + 1;
  every ArcAlignment of this family: the first segment's id + 1 (both copies; items 90/91, Autodesk sample family twins 2020 + 2024).
Refused when the Family's m_paramExprs holds no (extrusion, End) entry yet: Revit inserts one on the first label edit (not reproduced).
Measured shape only: one label between two HORIZONTAL ref planes, one Alignment to the TOP face of one unassociated extrusion whose end equals the
driven plane height. Base at height 0: byte-equal to Revit. Offset base (item 83, twins lu/lo: base = first reference = older = lower plane, else
refused; the extrusion bottom may be locked to the base plane, then Revit also adds the base plane to the regen parents): Revit's new heights come from
its constraint solver, 1-3 ulp off the closed form we write (base + value), so those outputs equal Revit up to <= 4 ulp (rfa_twin_compare.compare_ulp). Every value is located by typed field and verified by count; anything else is refused."""
import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as EXT, rfa_set_driving_param as DP

YEARS = {'2021', '2022', '2023', '2024', '2025', '2026'}      # Revit twins per year equal at header+item+record (item 72); 2021 twins equal too (item 80); 2020 has no template
TOL = 1e-9
OFFSET_YEARS = {'2021', '2022', '2023', '2024', '2025', '2026'}      # items 83/85: offset-base edits proven by Revit twins (ulp-equal) + VM per year
# (innermost field, byte offset inside it) of every height copy Revit 2024 rewrites (twins ld_a -> ld_b and ld_b -> ld_bc): only z components of points
# and the dimension's own value; x/y components and reference lengths that happen to equal the height are left alone by Revit (ld_b: width 3.0 = height 3.0)
PLANE_Z = {('Plane.m_origin', 16): 2}
ALIGN_Z = {('Dimension.m_refPnts', 20): 1, ('Dimension.m_refPnts', 44): 1, ('DimSegInfo.m_origin', 16): 1, ('Dimension.m_oldOrigin', 16): 1,
           ('WitnessRefInfo.m_oldRefSegEnds', 16): 2, ('WitnessRefInfo.m_oldRefSegEnds', 40): 2, ('GLine.m_origin', 16): 1}
DIM_Z = {('Dimension.m_refPnts', 44): 1, ('DimSegInfo.m_lockedValue', 0): 1, ('DimSegValue.m_value', 0): 1,
         ('WitnessRefInfo.m_oldRefSegEnds', 16): 1, ('WitnessRefInfo.m_oldRefSegEnds', 40): 1}
DIM_MID = {('DimSegInfo.m_origin', 16): 1}
DIM_PT = {('Dimension.m_refPnts', 44): 1, ('WitnessRefInfo.m_oldRefSegEnds', 16): 1, ('WitnessRefInfo.m_oldRefSegEnds', 40): 1}      # offset base: split of DIM_Z
DIM_VAL = {('DimSegInfo.m_lockedValue', 0): 1, ('DimSegValue.m_value', 0): 1}
# collisions Revit leaves unchanged (measured): x component of a point, reference length
SAME_OK = {('Dimension.m_oldOrigin', 0), ('WitnessRefInfo.m_oldRefSegEnds', 0), ('WitnessRefInfo.m_oldRefSegEnds', 24), ('WitnessRefInfo.m_refLength', 0), ('GLine.m_origin', 0),
           ('Dimension.m_refPnts', 4), ('Dimension.m_refPnts', 28), ('DimSegInfo.m_origin', 0), ('Plane.m_origin', 0)}


def inner(i, log, k):
    """innermost parsed field holding record offset k: (name, offset inside it)"""
    f = sorted((l[3] - l[2], l[1], l[2] - i) for l in log if l[2] - i <= k < l[3] - i)
    return (f[0][1], k - f[0][2]) if f else ('?', 0)


def slots(s, i, q, log, value, want, name):
    """record offsets of the doubles equal to value at the wanted (field, offset) positions, exact count per position; any other copy must be in SAME_OK"""
    rec = s.J.get(i, q - i); hit = {}; other = []
    for k in range(len(rec) - 7):
        if not abs(struct.unpack_from('<d', rec, k)[0] - value) < TOL: continue      # NaN-safe
        fo = inner(i, log, k)
        if fo in want: hit.setdefault(fo, []).append(k)
        else: other.append((k, fo))
    got = {fo: len(v) for fo, v in hit.items()}
    if got != want: raise SE.Refused('%s: value %r at %s, measured layout %s' % (name, value, got, want))
    bad = [x for x in other if x[1] not in SAME_OK]
    if bad: raise SE.Refused('%s holds %r outside the measured fields: %s' % (name, value, bad[:4]))
    return sorted(k for v in hit.values() for k in v)


def plane_geo(s, e):
    """(normal, [z of every Plane.m_origin copy]) of a RefPlane record, or None"""
    i_, r_, l_, q_ = s.trace(e); g = {}; zs = []
    for l in l_:
        if l[3] - l[2] != 24: continue
        if l[1] == 'Plane.m_origin': zs.append(struct.unpack('<d', s.J.get(l[2] + 16, 8))[0])
        if l[1] in ('Plane.m_xVec', 'Plane.m_yVec') and l[1] not in g: g[l[1]] = struct.unpack('<3d', s.J.get(l[2], 24))
    if not zs or len(g) != 2: return None
    x, y = g['Plane.m_xVec'], g['Plane.m_yVec']
    return (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]), zs


def owners(s, eid):
    b = struct.pack(s.ctx.IDF, eid); occ = SE.occurrences(s.sp, [b])[b]; out = set()
    for e in sorted(s.known_ids()):
        if e == eid: continue
        try: a0, _r, l0, b0 = s.trace(e)
        except Exception: continue
        os_ = [o for o in occ if a0 <= o < b0]
        if os_ and (any(l[2] == o and l[3] - l[2] == s.ctx.W for l in l0 for o in os_) or [o for o in os_ if not any(l[2] <= o < l[3] for l in l0)]): out.add(e)
    return out


def cls(s, e):
    try: return s.template(e)['cls']
    except Exception: return '?'


def field_ids(s, log, name):
    return [int.from_bytes(s.J.get(l[2], l[3] - l[2]), 'little', signed=True) for l in log if l[1] == name and l[3] - l[2] == s.ctx.W]


def sketch_edits(s, fid):
    """VarSketch records of family fid: (eid, i, q, r, edits). Cache-less: insert the empty cache (tags copied from an existing cache of this file); else use count + 1."""
    sk = [e for e in sorted(s.known_ids()) if cls(s, e) == 'VarSketch']; mine = []; tmpl = None
    for e in sk:
        i, r, log, q = s.trace(e)
        if field_ids(s, log, 'Element.m_famId') != [fid]: continue
        gc = [l for l in log if l[1] == 'VarSketch.m_oGuessCache']
        if len(gc) != 1: raise SE.Refused('VarSketch %d: %d guess-cache fields' % (e, len(gc)))
        mine.append((e, i, r, log, q, gc[0]))
        g = s.J.get(gc[0][2], gc[0][3] - gc[0][2])
        if g != b'\0\0\0\0' and tmpl is None:
            ga = [l for l in log if l[1] == 'VarSketchGuessCache.m_guessArr']
            if len(ga) == 1: tmpl = (g, s.J.get(ga[0][2], ga[0][3] - ga[0][2]))
    if not mine: raise SE.Refused('no VarSketch of family %d' % fid)
    out = []
    for e, i, r, log, q, gc in mine:
        g = s.J.get(gc[2], gc[3] - gc[2])
        if g == b'\0\0\0\0':
            if tmpl is None or len(tmpl[0]) != 6 or len(tmpl[1]) != 10: raise SE.Refused('no existing guess cache in this file to take the class tags from')
            # Revit 2024 twins ld_a -> ld_b (sketches 482/485/502, solved against Revit's bytes, unique): the pointer goes inline; the cache body
            # (m_pSketch 2, m_guessArr (1, ptr), m_nPar 0) is serialized right after the parameter-plane sub-object (before the 2nd Envelope.m_corners);
            # its child VarSketchGuess (m_values empty, m_useCount 1) right before the record's last field (4-byte ElementIdIndexPairSet.m_data)
            env = [l for l in log if l[1] == 'Envelope.m_corners']; last = log[-1]
            if len(env) != 2 or last[1] != 'ElementIdIndexPairSet.m_data' or last[3] != q or last[3] - last[2] != 4:
                raise SE.Refused('VarSketch %d: layout differs from the measured one (2 envelopes, trailing 4-byte ElementIdIndexPairSet)' % e)
            body = b'\x02\0\0\0' + tmpl[1] + b'\0\0\0\0'; child = b'\0\0\0\0' + b'\x01\0\0\0'
            out.append((e, i, q, r, [(gc[2], 4, tmpl[0]), (env[1][2], 0, body), (last[2], 0, child)]))
        else:
            uc = [l for l in log if l[1] == 'VarSketchGuess.m_useCount']
            # item 90/91 (Revit 2020 + 2024 twins on the Autodesk sample family, sketches with 2 and 11 guesses): only the LAST guess's use count + 1
            if not uc or any(l[3] - l[2] != 4 for l in uc): raise SE.Refused('VarSketch %d: %d guess use counters of unexpected layout' % (e, len(uc)))
            n = struct.unpack('<I', s.J.get(uc[-1][2], 4))[0]; out.append((e, i, q, r, [(uc[-1][2], 4, struct.pack('<I', n + 1))]))
    return out


def end_expr_present(s, fid, X):
    """item 90/91 (Revit 2020 + 2024 twins on the Autodesk sample family): the Family's FamDimConstrMgrImpl.m_paramExprs holds one entry per
    parameter-driven element value: (element, -1/-2, 1.0, built-in parameter, owner, ...). When the extrusion's End (-1001801) has no entry yet,
    Revit's first label edit INSERTS one (ls20/ls24 a->b: 3 -> 4 entries); that insertion is not reproduced, so the edit is refused then."""
    i, r, log, q = s.trace(fid)
    pe = [l for l in log if l[1] == 'FamDimConstrMgrImpl.m_paramExprs']
    if len(pe) != 1: raise SE.Refused('Family %d: %d parameter expression tables (expected 1)' % (fid, len(pe)))
    v = [int.from_bytes(s.J.get(m[2], m[3] - m[2]), 'little', signed=True) for m in log if pe[0][2] <= m[2] < pe[0][3] and m[1] == 'ElementId.m_id' and m[3] - m[2] in (4, 8)]
    return any(v[k] == X and -1001801 in v[k + 1:k + 3] for k in range(len(v)))


def arc_alignment_edits(s, fid):
    """item 90/91 (Revit 2020 + 2024 twins ls20/ls24 on the Autodesk sample family, ArcAlignment 6740): every label edit gives an arc alignment's
    FIRST dimension segment a new id: DimSegInfoId.m_id1 of the segment with m_equalitySegNumber 0 and the dimension-level copy (after
    Dimension.m_dimSketchPlaneId), equal before, both + 1; the second segment's id stays; linear Alignments are not touched. Only that layout
    (two segments + one dimension-level id, 4-byte counters) of this family; anything else refused."""
    out = []
    for e in sorted(s.known_ids()):
        if cls(s, e) != 'ArcAlignment': continue
        i, r, log, q = s.trace(e)
        if field_ids(s, log, 'Element.m_famId') != [fid]: continue
        ids = [(k, l) for k, l in enumerate(log) if l[1] == 'DimSegInfoId.m_id1']
        if len(ids) != 3 or any(l[3] - l[2] != 4 for k, l in ids): raise SE.Refused('ArcAlignment %d: %d segment ids (measured layout: 3)' % (e, len(ids)))
        eq = [k2 for k2, l in enumerate(log) if l[1] == 'DimSegInfo.m_equalitySegNumber']
        if len(eq) != 2 or [struct.unpack('<I', s.J.get(log[k2][2], 4))[0] for k2 in eq] != [0, 1] or not (eq[0] < ids[0][0] < eq[1] < ids[1][0]) or log[ids[2][0] - 1][1] != 'Dimension.m_dimSketchPlaneId':
            raise SE.Refused('ArcAlignment %d: segment layout differs from the measured one' % e)
        v0, v2 = (struct.unpack('<I', s.J.get(ids[j][1][2], 4))[0] for j in (0, 2))
        if v0 != v2: raise SE.Refused('ArcAlignment %d: first segment id %d and dimension-level copy %d differ (not measured)' % (e, v0, v2))
        out.append((e, i, q, r, [(ids[0][1][2], 4, struct.pack('<I', v0 + 1)), (ids[2][1][2], 4, struct.pack('<I', v0 + 1))]))
    return out


def regen_parents_edit(s, X, P, extra=()):
    """Revit 2024 twins ld_a -> ld_b/ld_c: the first label edit adds the extrusion's sketch plane and the driven ref plane to the extrusion header's
    ElementParents.m_regenOnly (ascending ids); a file that already lists them (ld_b -> ld_bc) is unchanged. Returns header edits [(abs off, old len, bytes)]."""
    T = s.template(X); W = s.ctx.W; hk = T['_hk']; hdr = T['hdr']
    ro = [l for l in T['hlog'] if l[0] == 'ElementParents.m_regenOnly']
    ap = [l for l in T['hlog'] if l[0] == 'ElementParents.m_appearanceParents']
    if len(ro) != 1 or len(ap) != 1: raise SE.Refused('extrusion %d header: %d regen-only / %d appearance parent lists' % (X, len(ro), len(ap)))
    a, b = ro[0][1], ro[0][2]; n = struct.unpack_from('<I', hdr, a)[0]
    if b - a != 4 + n * W: raise SE.Refused('extrusion %d: regen-only list layout (%d bytes for %d ids)' % (X, b - a, n))
    ids = [int.from_bytes(hdr[a + 4 + W * k:a + 4 + W * (k + 1)], 'little', signed=True) for k in range(n)]
    if ids != sorted(ids): raise SE.Refused('extrusion %d: regen-only parents %s not ascending' % (X, ids))
    a2 = ap[0][1]; m = struct.unpack_from('<I', hdr, a2)[0]
    apids = [int.from_bytes(hdr[a2 + 4 + W * k:a2 + 4 + W * (k + 1)], 'little', signed=True) for k in range(m)]
    sks = [e for e in apids if cls(s, e) == 'VarSketch']
    if len(sks) != 1: raise SE.Refused('extrusion %d: %d sketches among its appearance parents %s' % (X, len(sks), apids))
    _i, _r, slog, _q = s.trace(sks[0]); sp = field_ids(s, slog, 'Sketch.m_sketchPlaneId')
    if len(sp) != 1 or cls(s, sp[0]) != 'SketchPlane': raise SE.Refused('sketch %d: sketch plane %s' % (sks[0], sp))
    add = {sp[0], P} | set(extra)      # twin lo (bottom locked to the base plane): Revit also adds the base plane
    want = sorted(set(ids) | add)
    if want == ids: return []
    if set(ids) & add: raise SE.Refused('extrusion %d: regen-only parents %s hold only part of %s (not measured)' % (X, ids, sorted(add)))
    body = struct.pack('<I', len(want)) + b''.join(struct.pack(s.ctx.IDF, e) for e in want); grow = len(body) - (b - a)
    Lh = struct.unpack_from('<I', hdr, W)[0]; hlen = len(hdr)
    if Lh != hlen - W - 4 or s.J.get(hk + hlen, 4) != struct.pack('<I', Lh): raise SE.Refused('extrusion %d header length / next-record prefix not as measured' % X)
    return [(hk + W, 4, struct.pack('<I', Lh + grow)), (hk + a, b - a, body), (hk + hlen, 4, struct.pack('<I', Lh + grow))]


def main(a):
    try: src, dst, did, new = a[0], a[1], int(a[2]), float(a[3])
    except (ValueError, IndexError) as e: print('refused: bad arguments (%s)' % e); return 2
    if os.path.exists(dst): print('refused: output exists'); return 2
    try:
        yr = str(SE.file_version(src))
        if yr not in YEARS: raise SE.Refused('Revit year %s: label edits measured on Revit %s only' % (yr, '/'.join(sorted(YEARS))))
        s = SE.Session(src); EXT.prime_id_occurrences(s)
        if cls(s, did) != 'LinearDimString': raise SE.Refused('element %d is %s, not a LinearDimString' % (did, cls(s, did)))
        di, dr, dlog, dq = s.trace(did)
        pids = field_ids(s, dlog, 'DimSegInfo.m_paramId')
        if pids and all(x < 0 for x in pids): raise SE.Refused('dimension %d is not labelled (no family parameter on its %d segment(s)): nothing to edit' % (did, len(pids)))      # item 106: was reported as 'carries [-1] labels'
        if len(pids) != 1 or pids[0] < 0: raise SE.Refused('dimension %d carries %s labels (need exactly one family parameter)' % (did, pids))
        pid = pids[0]; refs_o = list(dict.fromkeys(field_ids(s, dlog, 'GeomRef.m_elemId'))); refs = sorted(refs_o)
        planes = [e for e in refs if cls(s, e) == 'RefPlane']
        if len(planes) != 2 or len(refs) != 2: raise SE.Refused('dimension references %s (classes %s): need exactly two RefPlanes (base + driven)' % (refs, [cls(s, e) for e in refs]))
        zs = {e: plane_geo(s, e) for e in planes}
        if any(g is None for g in zs.values()): raise SE.Refused('a referenced plane has no 24-byte Plane.m_origin / xVec / yVec: %s' % zs)
        if any(abs(abs(n[2]) - 1) > TOL for n, z in zs.values()): raise SE.Refused('dimension between non-horizontal planes (width/depth: a profile edit, not measured)')
        zs = {e: z for e, (n, z) in zs.items()}
        if any(len(set(z)) != 1 for z in zs.values()): raise SE.Refused('plane origin copies disagree: %s' % zs)
        # c6x-opusfams 2026-12-02 (items 83, 86): Revit keeps the OLDER plane and moves the newer one (twins: lu/lo/r1 base older -> top moves; r2 base
        # created after the top -> Revit moves the BASE plane, even though the extrusion top is locked to the top plane). Moving the base is not supported;
        # r1 (dimension drawn top -> base) is stored base-first. Admitted only where first stored reference = older = lower plane.
        lo_ = min(planes, key=lambda e: zs[e][0])
        if min(planes) != lo_: raise SE.Refused('the newer plane %d is the lower one: Revit moves it (twin r2), moving the base plane is not supported' % lo_)
        if not (refs_o[0] == lo_ == min(planes)): raise SE.Refused('base plane ambiguous: first reference %d, older %d, lower %d (measured only when they agree)' % (refs_o[0], min(planes), lo_))
        base = [lo_]; P = max(planes); zb = zs[lo_][0]; zp = zs[P][0]
        if zb != 0 and yr not in OFFSET_YEARS: raise SE.Refused('offset base plane (z %r) measured on Revit %s only' % (zb, '/'.join(sorted(OFFSET_YEARS))))
        if not zp > zb + TOL: raise SE.Refused('driven plane %d is not above the base plane %d' % (P, lo_))
        pi, pr, plog, pq = s.trace(P)
        # the plane's height = old value; the extrusion end must equal it, and so must the label value
        pown = owners(s, P); al = [e for e in pown if cls(s, e) == 'Alignment']; pf = [e for e in pown if cls(s, e) == 'Family']
        if len(pf) > 1: raise SE.Refused('RefPlane %d is listed by %d Family records' % (P, len(pf)))
        if pown - {did} - set(al) - set(pf): raise SE.Refused('RefPlane %d is referenced by %s besides the dimension and alignments' % (P, sorted((e, cls(s, e)) for e in pown - {did} - set(al))))
        if len(al) != 1: raise SE.Refused('RefPlane %d has %d alignments (measured: 1)' % (P, len(al)))
        A = al[0]; ai, ar, alog, aq = s.trace(A); arefs = sorted(set(field_ids(s, alog, 'GeomRef.m_elemId')) - {P})
        if len(arefs) != 1 or cls(s, arefs[0]) != 'ExtrusionElem': raise SE.Refused('alignment %d locks %s to the plane (need exactly one extrusion)' % (A, arefs))
        X = arefs[0]; xown = owners(s, X)
        # twin lo: the extrusion bottom may be locked to the BASE plane by one more Alignment (base plane -> this extrusion only); Revit leaves it unchanged
        balx = [e for e in xown - {A} if cls(s, e) == 'Alignment' and set(field_ids(s, s.trace(e)[2], 'GeomRef.m_elemId')) == {base[0], X}]
        if len(balx) > 1: raise SE.Refused('extrusion %d has %d bottom alignments to the base plane (measured: at most 1)' % (X, len(balx)))
        if {cls(s, e) for e in xown - {A} - set(balx)} - EXT.REFERRER_OK: raise SE.Refused('extrusion %d is referenced by %s besides its family, sketch and the alignment' % (X, sorted((e, cls(s, e)) for e in xown - {A})))
        xi, xr, xlog, xq = s.trace(X)
        if any(l[1].startswith('ParamIdPair.') for l in xlog): raise SE.Refused('extrusion %d has parameter associations' % X)
        T = s.template(X); W = s.ctx.W; zk = T['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; body = s.J.get(zk + W + 8, L)
        xend = struct.unpack_from('<d', body, 72 if W == 8 else 68)[0]
        if zp != xend: raise SE.Refused('plane height %r differs from the extrusion end %r (face locked at an offset: not measured)' % (zp, xend))
        if balx and struct.unpack_from('<d', body, (72 if W == 8 else 68) - 24)[0] != zb: raise SE.Refused('extrusion bottom locked to the base plane but its start differs from the plane height')
        old = zp - zb; zp_new = zb + new
        if abs(old - new) < 1e-12: raise SE.Refused('new value equals the current one')
        fams = DP.family_ids(src); cand = []
        for f in fams:
            sl = DP.type_value_slots(s, f, struct.pack(s.ctx.IDF, pid), yr=yr)
            if sl is not None: cand.append((f, sl))
        if len(cand) != 1: raise SE.Refused('%d Family records hold a type table for parameter %d' % (len(cand), pid))
        fid, (hits, mirror) = cand[0]; fi, fr, flog, fq = s.trace(fid); frec = s.J.get(fi, fq - fi)
        if any(abs(struct.unpack_from('<d', frec, k)[0] - old) > 1e-12 for k in hits): raise SE.Refused('label value %s differs from the extrusion end %r' % ([struct.unpack_from('<d', frec, k)[0] for k in hits], old))
        # plane, alignment, dimension slots by field and value; the base reference must sit at 0 so the dimension midpoint is old/2
        ps = slots(s, pi, pq, plog, zp, PLANE_Z, 'plane'); as_ = slots(s, ai, aq, alog, zp, ALIGN_Z, 'alignment')
        if zb == 0:
            ds = slots(s, di, dq, dlog, old, DIM_Z, 'dimension'); dsv = []
        else:      # offset base (twins lu/lo): point z copies hold the plane height, the value copies hold the label value
            ds = slots(s, di, dq, dlog, zp, DIM_PT, 'dimension points'); dsv = slots(s, di, dq, dlog, old, DIM_VAL, 'dimension value')
        dm = slots(s, di, dq, dlog, zb + old / 2, DIM_MID, 'dimension midpoint')
        if not end_expr_present(s, fid, X): raise SE.Refused('Family %d: no parameter expression entry for extrusion %d End yet; Revit inserts one on the first label edit (not reproduced)' % (fid, X))
        sk = sketch_edits(s, fid); arcs = arc_alignment_edits(s, fid); rp = regen_parents_edit(s, X, P, base if balx else ())
        # apply: extrusion (all its own guards; the Alignment referrers are part of this edit or untouched by Revit), then records
        EXT.patch_end(s, X, zp_new, yr, _allow_assoc=True, _allow_classes={'Alignment': 1 + len(balx)}, _hdr_by_field=True, _own_spans=[(pi, pq), (ai, aq), (di, dq), (fi, fq)])
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', new)) for k in sorted({*hits, *mirror})], 'label parameter value')
        s._modify(pi, pq, pr, [(pi + k, 8, struct.pack('<d', zp_new)) for k in ps], 'plane height')
        s._modify(ai, aq, ar, [(ai + k, 8, struct.pack('<d', zp_new)) for k in as_], 'alignment')
        s._modify(di, dq, dr, [(di + k, 8, struct.pack('<d', zp_new)) for k in ds] + [(di + k, 8, struct.pack('<d', new)) for k in dsv] + [(di + k, 8, struct.pack('<d', zb + new / 2)) for k in dm], 'dimension')
        for e, i_, q_, r_, ed in sk: s._modify(i_, q_, r_, ed, 'solver guess cache')
        for e, i_, q_, r_, ed in arcs: s._modify(i_, q_, r_, ed, 'arc alignment segment id')
        for off, ol, nb in rp: s._replace(off, ol, nb, 'extrusion regen parents')
        s.write(dst, mode=DP.wmode(yr))      # 'auto' (shift) before 2024: Revit 2020-2023 do not open fit outputs
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: %s: %s' % (type(e).__name__, str(e)[:120])); return 2
    print('ok: label parameter %d -> %r: plane %d, alignment %d, dimension %d, extrusion %d, Family %d, %d sketches -> %s' % (pid, new, P, A, did, X, fid, len(sk), dst)); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
