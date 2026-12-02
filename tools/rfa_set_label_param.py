#!/usr/bin/env python3
"""rfa_set_label_param.py IN.rfa OUT.rfa DIM_EID NEW_VALUE   (LAB TOOL, not wired into any product path)

Sets the family parameter that LABELS a linear dimension, the way Revit's FamilyManager.Set does when the dimension drives a reference plane and an
extrusion face is locked to that plane (c6x-opusfams 2026-12-02 items 56/66-68, Revit 2024 twins ld_a -> ld_b / ld_c / ld_bc). Revit changes exactly:
  Family record: the type value (current FamilyParams + FamilyTypeTable.m_pairs[m_idx] + blank-named mirror; rfa_set_driving_param.type_value_slots);
  RefPlane: Plane.m_origin copies of the plane height;
  Alignment (plane <-> extrusion face): reference points, segment info, old origin, witness refs, line origin;
  LinearDimString: reference points, segment info (incl. the segment midpoint), witness refs;
  ExtrusionElem: the end-offset edit of rfa_set_extrusion_end (Z item, header, R, Z state byte);
  every VarSketch of this family: solver guess cache inserted (28 bytes, empty) or its use count + 1.
Measured shape only: one label, base reference at height 0, a horizontal plane, one Alignment to the TOP face of one unassociated extrusion
whose end equals the plane height. Every value is located by typed field and verified by count; anything else is refused."""
import sys, os, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rvtballet import segedit as SE
import rfa_set_extrusion_end as EXT, rfa_set_driving_param as DP

YEARS = {'2024'}
TOL = 1e-9
ALIGN_FIELDS = {'Dimension.m_refPnts', 'Dimension.m_ArrSegInfo', 'Dimension.m_oldOrigin', 'DimWithSegRefs.m_witnessRefs', 'GLine.m_origin'}
DIM_FIELDS = {'Dimension.m_refPnts', 'Dimension.m_ArrSegInfo', 'DimWithSegRefs.m_witnessRefs'}
COUNTS = {'plane': 2, 'align': 9, 'dim': 5, 'dim_mid': 1}      # Revit 2024 twin ld_a -> ld_b


def dbl_slots(s, i, log, fields, value):
    """record-relative offsets of 8-byte doubles equal to value inside the innermost parsed spans of the given field names"""
    rec_hits = set()
    for l in log:
        if l[1] not in fields: continue
        a, b = l[2], l[3]
        for o in range(a, b - 7):
            if abs(struct.unpack('<d', s.J.get(o, 8))[0] - value) < TOL: rec_hits.add(o - i)
    return sorted(rec_hits)


def all_dbl(s, i, q, value):
    rec = s.J.get(i, q - i); return [k for k in range(len(rec) - 7) if abs(struct.unpack_from('<d', rec, k)[0] - value) < TOL]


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
            if len(uc) != 1 or uc[0][3] - uc[0][2] != 4: raise SE.Refused('VarSketch %d: %d guess use counters (expected 1)' % (e, len(uc)))
            n = struct.unpack('<I', s.J.get(uc[0][2], 4))[0]; out.append((e, i, q, r, [(uc[0][2], 4, struct.pack('<I', n + 1))]))
    return out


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
        if len(pids) != 1 or pids[0] < 0: raise SE.Refused('dimension %d carries %s labels (need exactly one family parameter)' % (did, pids))
        pid = pids[0]; refs = sorted(set(field_ids(s, dlog, 'GeomRef.m_elemId')))
        planes = [e for e in refs if cls(s, e) == 'RefPlane']
        if len(planes) != 2 or len(refs) != 2: raise SE.Refused('dimension references %s (classes %s): need exactly two RefPlanes (base + driven)' % (refs, [cls(s, e) for e in refs]))
        def plane_z(e):      # z of every Plane.m_origin (24-byte xyz) in the plane record
            i_, r_, l_, q_ = s.trace(e)
            return [struct.unpack('<d', s.J.get(l[2] + 16, 8))[0] for l in l_ if l[1] == 'Plane.m_origin' and l[3] - l[2] == 24]
        zs = {e: plane_z(e) for e in planes}
        if any(not z for z in zs.values()): raise SE.Refused('a referenced plane has no 24-byte Plane.m_origin: %s' % zs)
        base = [e for e in planes if all(abs(z) < TOL for z in zs[e])]
        if len(base) != 1: raise SE.Refused('need exactly one base plane at height 0 among %s (origin z %s)' % (planes, zs))
        P = [e for e in planes if e != base[0]][0]; pi, pr, plog, pq = s.trace(P)
        if len(set(round(z, 12) for z in zs[P])) != 1: raise SE.Refused('driven plane %d origin copies disagree: %s' % (P, zs[P]))
        # the plane's height = old value; the extrusion end must equal it, and so must the label value
        pown = owners(s, P); al = [e for e in pown if cls(s, e) == 'Alignment']; pf = [e for e in pown if cls(s, e) == 'Family']
        if len(pf) > 1: raise SE.Refused('RefPlane %d is listed by %d Family records' % (P, len(pf)))
        if pown - {did} - set(al) - set(pf): raise SE.Refused('RefPlane %d is referenced by %s besides the dimension and alignments' % (P, sorted((e, cls(s, e)) for e in pown - {did} - set(al))))
        if len(al) != 1: raise SE.Refused('RefPlane %d has %d alignments (measured: 1)' % (P, len(al)))
        A = al[0]; ai, ar, alog, aq = s.trace(A); arefs = sorted(set(field_ids(s, alog, 'GeomRef.m_elemId')) - {P})
        if len(arefs) != 1 or cls(s, arefs[0]) != 'ExtrusionElem': raise SE.Refused('alignment %d locks %s to the plane (need exactly one extrusion)' % (A, arefs))
        X = arefs[0]; xown = owners(s, X)
        if {cls(s, e) for e in xown - {A}} - EXT.REFERRER_OK: raise SE.Refused('extrusion %d is referenced by %s besides its family, sketch and the alignment' % (X, sorted((e, cls(s, e)) for e in xown - {A})))
        xi, xr, xlog, xq = s.trace(X)
        if any(l[1].startswith('ParamIdPair.') for l in xlog): raise SE.Refused('extrusion %d has parameter associations' % X)
        T = s.template(X); W = s.ctx.W; zk = T['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; body = s.J.get(zk + W + 8, L)
        old = struct.unpack_from('<d', body, 72 if W == 8 else 68)[0]
        if abs(zs[P][0] - old) > TOL: raise SE.Refused('plane height %r differs from the extrusion end %r (face locked at an offset: not measured)' % (zs[P][0], old))
        if abs(old - new) < 1e-12: raise SE.Refused('new value equals the current one')
        fams = DP.family_ids(src); cand = []
        for f in fams:
            sl = DP.type_value_slots(s, f, struct.pack(s.ctx.IDF, pid), yr=yr)
            if sl is not None: cand.append((f, sl))
        if len(cand) != 1: raise SE.Refused('%d Family records hold a type table for parameter %d' % (len(cand), pid))
        fid, (hits, mirror) = cand[0]; fi, fr, flog, fq = s.trace(fid); frec = s.J.get(fi, fq - fi)
        if any(abs(struct.unpack_from('<d', frec, k)[0] - old) > 1e-12 for k in hits): raise SE.Refused('label value %s differs from the extrusion end %r' % ([struct.unpack_from('<d', frec, k)[0] for k in hits], old))
        # plane, alignment, dimension slots by field and value; the base reference must sit at 0 so the dimension midpoint is old/2
        ps = dbl_slots(s, pi, plog, {'Plane.m_origin'}, old); as_ = dbl_slots(s, ai, alog, ALIGN_FIELDS, old)
        ds = dbl_slots(s, di, dlog, DIM_FIELDS, old); dm = dbl_slots(s, di, dlog, {'Dimension.m_ArrSegInfo'}, old / 2)
        got = {'plane': len(ps), 'align': len(as_), 'dim': len(ds), 'dim_mid': len(dm)}
        if got != COUNTS: raise SE.Refused('value slots %s differ from the measured layout %s' % (got, COUNTS))
        for nm, (i_, q_, sl) in {'plane': (pi, pq, ps), 'align': (ai, aq, as_), 'dim': (di, dq, ds)}.items():
            if set(all_dbl(s, i_, q_, old)) - set(sl): raise SE.Refused('%s record holds the old value outside the measured fields' % nm)
        sk = sketch_edits(s, fid)
        # apply: extrusion (all its own guards; the one Alignment referrer is part of this edit), then records
        EXT.patch_end(s, X, new, yr, _allow_assoc=True, _allow_classes={'Alignment': 1})
        s._modify(fi, fq, fr, [(fi + k, 8, struct.pack('<d', new)) for k in sorted({*hits, *mirror})], 'label parameter value')
        s._modify(pi, pq, pr, [(pi + k, 8, struct.pack('<d', new)) for k in ps], 'plane height')
        s._modify(ai, aq, ar, [(ai + k, 8, struct.pack('<d', new)) for k in as_], 'alignment')
        s._modify(di, dq, dr, [(di + k, 8, struct.pack('<d', new)) for k in ds] + [(di + k, 8, struct.pack('<d', new / 2)) for k in dm], 'dimension')
        for e, i_, q_, r_, ed in sk: s._modify(i_, q_, r_, ed, 'solver guess cache')
        s.write(dst, mode='fit')
    except SE.Refused as e: print('refused:', e); return 2
    except Exception as e: print('refused: %s: %s' % (type(e).__name__, str(e)[:120])); return 2
    print('ok: label parameter %d -> %r: plane %d, alignment %d, dimension %d, extrusion %d, Family %d, %d sketches -> %s' % (pid, new, P, A, did, X, fid, len(sk), dst)); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
