#!/usr/bin/env python3
"""rfa_set_extrusion_end.py IN.rfa OUT.rfa EID NEW_END   (LAB TOOL, not wired into any product path)

Sets the EndOffset of a family Extrusion by patching the extrusion's Z item the way the Revit-made pairs showed (synthetic families, Revit 2024):
the end offset E sits as an unaligned double at Z body offsets 72 and 120, and every other changed slot holds E-StartOffset (31 slots at fixed offsets, same in a 2x2 and a 3x5 profile pair).
Each slot moves by the same delta. The Z stamp (Adler32) is rewritten and the partition is saved with the segment writer ('fit' layout).
Refuses (rc 2, nothing written) when the layout is not the one measured: slots at 72/120 disagree, fewer/more than 31 matching slots, multi-partition file, etc.
Evidence status: Z item byte-equal to Revit's own result; Revit 2024 VM readback of the rectangle result equals the Revit-made file (start 0.4, end 3.3, bbox z 0.4..3.3; synthetic, open dialogs not captured). Generic (hex/circ/tri) path: readback equal too, still guarded by the collision refusals."""
import sys, os, struct, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit as SE
SLOTS = (72, 120, 837, 869, 1063, 1095, 1160, 1176, 1402, 1434, 1499, 1515, 1741, 1773, 1838, 1854, 1983, 1999, 2134, 2416, 2449, 2482, 2590, 2623, 2656, 2764, 2797, 2830, 2938, 2971, 3004)      # identical in both Revit-made pairs (2x2 and 3x5 profile)
NSLOTS = len(SLOTS)
# c6x-opusfams 2026-12-02 (item 81): the 2924-byte Z item of 4-byte-id files (Revit 2022/2023 rectangle solid): 7 end + 24 depth slots at fixed offsets,
# identical in the 2022 and 2023 Revit twins (label fixture first and second edit, Material twin start 0.4 separating end from depth)
POS_SLOTS = {(2924, 4): ((68, 116, 2018, 2358, 2528, 2698, 2868),
                         (765, 797, 983, 1015, 1076, 1092, 1310, 1342, 1403, 1419, 1637, 1669, 1730, 1746, 1871, 1887, 2292, 2325, 2462, 2495, 2632, 2665, 2802, 2835))}


def patch_body_pos(body, W, g_new, d_new):
    """positional end/depth slots: every end slot must hold the same end value and every depth slot the same depth (bit-exact), else Refused"""
    ends, deps = POS_SLOTS[(len(body), W)]
    ev = {body[o:o + 8] for o in ends}; dv = {body[o:o + 8] for o in deps}
    if len(ev) != 1 or len(dv) != 1: raise SE.Refused('positional slots disagree (%d end values, %d depth values)' % (len(ev), len(dv)))
    nb = bytearray(body)
    for o in ends: struct.pack_into('<d', nb, o, g_new)
    for o in deps: struct.pack_into('<d', nb, o, d_new)
    return bytes(nb), len(ends) + len(deps)
MEASURED_Z = {8: {3060, 2463, 4234, 4254}, 4: {2924}}      # Z item sizes with Revit-made a/b pairs: rectangle solid/void, triangle, 2-arc circle, hexagon (2024+); rectangle 2020-2023


YEARS = {'2020', '2021', '2022', '2023', '2024', '2025', '2026'}      # c6x-opusfams 2026-11-22: Z item byte-equal to a Revit-made a/b pair (solid + void) for 2021/2022/2023/2025 and 2026 solid; 2020 added 2026-11-25 (Revit 2020 pair made from the Autodesk 2020 sample family: same 31 slots as 2021, solid and void)


def patch_body(body, new, depth=None):
    """-> (new body, slot count); raises SE.Refused when the measured layout does not hold"""
    if len(body) != 3060: raise SE.Refused('Z item is %d bytes: the slot layout was measured only on the 3060-byte Z item of a 4-sided rectangle profile (Autodesk sample families have 6912..9650-byte ones)' % len(body))
    e0, e1 = struct.unpack_from('<d', body, 72)[0], struct.unpack_from('<d', body, 120)[0]
    if e0 != e1 or not (-1e4 < e0 < 1e4): raise SE.Refused('end offset slots 72/120 disagree (%r vs %r)' % (e0, e1))
    s = struct.unpack_from('<d', body, 837)[0]; start = e0 - s
    nb = bytearray(body); n = 0
    for st in SLOTS:
        if st + 8 > len(nb): raise SE.Refused('slot %d outside the Z item' % st)
        v = struct.unpack_from('<d', nb, st)[0]
        for old, nw in ((e0, new), (e0 - start, new - start if depth is None else depth)):
            if abs(v - old) < 1e-12: struct.pack_into('<d', nb, st, nw); n += 1; break
        else: raise SE.Refused('slot %d holds %r, expected %r or %r' % (st, v, e0, e0 - start))
    return bytes(nb), n


def patch_body_generic(body, new, start, W=8, depth=None):
    """other profiles (hexagon 4254 B, 2-arc circle 4234 B, triangle 2463 B measured, 3 Revit-made pairs): the changed slots are exactly the unaligned doubles equal to E (end) or E-start.
    START comes from the R record. Value matching is only safe when those values cannot collide with profile coordinates: refuses when E or E-start is 0 or +-1, when slots 72/120 disagree, or when fewer than 8 slots match."""
    # c6x-opusfams 2026-11-26 (item 35): value matching is only trusted on Z item sizes with a Revit-made pair. A real 2022 family (3852-byte Z item) held one more double equal
    # to the old end inside the Z item that Revit's own edit (Revit-made twin) leaves unchanged; the size range 2000..12000 used to admit it (wrong slot patched, judge1 blind to it)
    if len(body) not in MEASURED_Z.get(W, ()): raise SE.Refused('Z item is %d bytes: value matching is only measured on %s-byte Z items (Revit-made pairs)' % (len(body), sorted(MEASURED_Z.get(W, ()))))
    o = 72 if W == 8 else 68      # c6x-opusfams: 4-byte-id files (2021-2023) store the end slots 4 bytes earlier (68/116; Revit-made a/b pairs 2021/2022/2023, 31 changed slots)
    e0, e1 = struct.unpack_from('<d', body, o)[0], struct.unpack_from('<d', body, o + 48)[0]
    if e0 != e1 or not (-1e4 < e0 < 1e4): raise SE.Refused('end offset slots 72/120 disagree (%r vs %r)' % (e0, e1))
    d0 = e0 - start
    for v in (e0, d0, new, new - start):
        if abs(v) < 1e-9 or abs(abs(v) - 1.0) < 1e-9: raise SE.Refused('value %r is 0 or +-1: value matching would collide with unit constants' % v)
    nb = bytearray(body); n = 0
    for i in range(len(body) - 7):
        v = struct.unpack_from('<d', body, i)[0]
        if abs(v - e0) < 1e-12: struct.pack_into('<d', nb, i, new); n += 1
        elif abs(v - d0) < 1e-12: struct.pack_into('<d', nb, i, new - start if depth is None else depth); n += 1
    if n < 8: raise SE.Refused('only %d slots matched' % n)
    return bytes(nb), n


# (start, lo, hi): Revit-saved files with this start offset and every end in [lo, hi] kept the same Z state byte (sweeps sw/sx/sb/sy, pairs fe*, 2021/2023/2024)
CLEAR_END_SEGMENTS = ((0.4, 0.7, 3.6), (0.0, 1.0, 2.5), (-2.0, -1.0, -0.3), (-0.5, 0.2, 0.2))
# (end, lo, hi): same for start edits at a fixed end (pair fe6_start: start 0.4 -> 0.9 at end 1.7)
CLEAR_START_SEGMENTS = ((1.7, 0.4, 0.9),)


def on_measured_segment(fixed_start, v_old, v_new, what):
    """True when the edited value moves inside one measured clear segment (end edit: start fixed; start edit: end fixed)."""
    segs = CLEAR_END_SEGMENTS if what == 'end' else CLEAR_START_SEGMENTS
    return any(abs(fixed_start - k) < 1e-9 and lo - 1e-9 <= min(v_old, v_new) and max(v_old, v_new) <= hi + 1e-9 for k, lo, hi in segs)


REFERRER_OK = {'Family', 'VarSketch'}      # records allowed to reference an edited sketch-based solid (its family + its own sketch)


def prime_id_occurrences(s):
    """Fill s.occ for every known element id in ONE pass over the partition (c6x-opusfams 2026-12-02, item 49): the per-id scan in Session.ids_occ costs a
    full decompress + find per id, so referrer_classes (one trace per known id) was O(ids x partition). Same result as occurrences(): every joined offset,
    any alignment, overlapping, including matches straddling member boundaries (each member is scanned with the next member's first W-1 bytes appended)."""
    import numpy as np
    W = s.ctx.W; dt = np.dtype('<u8' if W == 8 else '<u4'); ids = sorted(s.known_ids()); want = np.array(ids, dtype=dt)
    todo = [e for e in ids if e not in s.occ]
    if not todo: return
    sp = s.sp; hits = {e: [] for e in ids}; nxt = None
    n = len(sp.mem)
    for k in range(n - 1, -1, -1):      # backwards so the next member's head is at hand
        r = sp.member_raw(k); buf = r + (nxt or b''); base = sp.offs[k]
        if k + 1 < n and base + len(r) != sp.offs[k + 1]: buf = r      # not contiguous in joined order: no straddling
        for a in range(W):
            m = (len(buf) - a) // W
            if m <= 0: continue
            v = np.frombuffer(buf, dtype=dt, count=m, offset=a); idx = np.nonzero(np.isin(v, want))[0]
            for j in idx.tolist():
                o = a + j * W
                if o < len(r): hits[int(v[j])].append(base + o)
        nxt = r[:W - 1]
    for e in todo: s.occ[e] = sorted(hits[e])


def referrer_classes(s, eid):
    """Classes of the OTHER records that reference the element id (an id-width parsed field at the occurrence, or an occurrence outside any parsed field). c6x-opusfams 2026-12-02 (item 45): Revit-made twins of real 2024 edits kept the old end
    where Alignment records (locked alignments) reference the extrusion (tw01/tw02: {Family, VarSketch, Alignment x2}); unconstrained ones are referenced
    only by {Family, VarSketch}. Any other referrer = a constraint Revit re-applies on regeneration, which open does not run (judge1 cannot see it)."""
    import collections
    prime_id_occurrences(s); occ = s.ids_occ([eid])[eid]; out = collections.Counter()
    for e in sorted(s.known_ids()):
        if e == eid: continue
        try: a0, _r, _l, b0 = s.trace(e)
        except Exception: continue
        os_ = [o for o in occ if a0 <= o < b0]
        if not os_: continue
        W = s.ctx.W; typed = any(l[2] == o and l[3] - l[2] == W for l in _l for o in os_)
        unparsed = [o for o in os_ if not any(l[2] <= o < l[3] for l in _l)]      # id bytes outside every parsed field: cannot tell -> treat as a referrer
        if typed or unparsed:      # untyped hits INSIDE another parsed field are data that happens to equal the id (4-byte ids, e.g. 2022 line patterns)
            try: out[s.template(e)['cls']] += 1
            except Exception: out['?'] += 1
    return out


ZSTATE_WRITE_YEARS = {'2020', '2021', '2022', '2023', '2024', '2025', '2026'}      # Revit sweeps + twins (2020-2026; 2020: fixture sweep 8/8, 11/11 cross-edits equal; 2022/2025/2026: 24 sweep files, 52/52 cross-edits equal) + VM judge1 (2026-12-02); other years: only byte-unchanged edits until their sweep

def zstate_offset(body, W):
    """Offset of the Z state byte, or None. c6x-opusfams 2026-12-02: real-file scan (300 local .rfa, 2701 extrusions, 14+ Z item sizes): the byte sits right
    before the constant 04 c0 08 00 at a FIXED offset, 159 for 8-byte ids (ff ff ff ff at 152) and 139 for 4-byte ids (anchor at 144); found in 2700/2701,
    model == stored byte in 2505/2505 where defined, every undefined case stores 0x01 (level-up)."""
    if W == 8 and len(body) > 164 and body[152:156] == b'\xff\xff\xff\xff' and body[160:164] == b'\x04\xc0\x08\x00': return 159
    if W == 4 and len(body) > 148 and body[144:148] == b'\x04\xc0\x08\x00': return 139
    return None


def zstate_model(s, e, margin=1e-6):
    """Z state byte Revit stores for an extrusion spanning [s, e] (base level only), or None outside the measured model / within margin of a cell edge.
    Revit 2021/2023/2024 sweeps, 119 points, pre-registered falsification (c6x-opusfams 2026-12-02, item 38f): c = (s+e)/2, cell k = ceil((c-2)/4) holds c in
    (4k-2, 4k+2]; the interval must fit the expanded cell [4k-4, 4k+4], else Revit moves it a level up (0x01, not modelled). byte = |k| << 3 | 0x04 if s+e < 0. Measured k: -1..4."""
    import math
    c = (s + e) / 2.0; k = math.ceil((c - 2.0) / 4.0)
    if not -1 <= k <= 4: return None
    if min(abs(c - (4 * k - 2)), abs(c - (4 * k + 2)), abs(s - (4 * k - 4)), abs(e - (4 * k + 4)), abs(s + e)) < margin: return None
    if s < 4 * k - 4 or e > 4 * k + 4: return None
    return (abs(k) << 3) | (0x04 if s + e < 0 else 0)

# c6x-opusfams 2026-12-02 (item 64): associations that do not drive geometry. 590/701 real 2024+ parameter-associated extrusions are MATERIAL-associated
# (BuiltInParameter -1002107); the item-35 real cases where Revit kept the old end were explained by locked alignments (referrer guard, item 45). Revit 2024 twin
# ma_a -> ma_b (Material associated to family parameter Mat, EndOffset 1.7 -> 1.8): our output equals Revit's for every record. Admitted per year with a twin.
ASSOC_OK_PROPS = {-1002107}
ASSOC_OK_YEARS = {'2020', '2021', '2022', '2023', '2024', '2025', '2026'}      # Revit twins ma_b (2024) + my<year>_b (stripped Autodesk sample bases), record-equal


def check_assoc(s, log, yr):
    pairs = [l for l in log if l[1].startswith('ParamIdPair.')]
    if not pairs: return
    props = [int.from_bytes(s.J.get(l[2], l[3] - l[2]), 'little', signed=True) for l in pairs if l[1] == 'ParamIdPair.m_elemPropId']
    if str(yr) not in ASSOC_OK_YEARS or not props or set(props) - ASSOC_OK_PROPS:
        raise SE.Refused('the extrusion has parameters associated with family parameters (ParamIdPair, element properties %s): only %s (non-geometric) is proven by Revit twins, in %s' % (sorted(set(props)), sorted(ASSOC_OK_PROPS), '/'.join(sorted(ASSOC_OK_YEARS))))


def patch_end(s, eid, new, yr, _allow_assoc=False, _allow_classes=None, _hdr_by_field=False, _own_spans=()):
    """apply the end-offset edit of extrusion eid to session s (no write); returns (old end offset, patched Z slot count). Raises SE.Refused."""
    T = s.template(eid); W = s.ctx.W
    if T['cls'] != 'ExtrusionElem': raise SE.Refused('element %d is %s, not ExtrusionElem' % (eid, T['cls']))
    zk = T['_zk']; L = struct.unpack('<I', s.J.get(zk + W + 4, 4))[0]; body = s.J.get(zk + W + 8, L)
    if zlib.adler32(body) & 0xffffffff != struct.unpack('<I', s.J.get(zk + W, 4))[0]: raise SE.Refused('Z stamp does not match its body')
    e0 = struct.unpack_from('<d', body, 72 if W == 8 else 68)[0]
    i, r, log, q = s.trace(eid)
    dbl = [l for l in log if l[1] == 'ParamValueDouble.m_value' and l[3] - l[2] == 8]
    # c6x-opusfams 2026-11-26 (item 35, severity 1 for this lab tool): an element parameter ASSOCIATED with a family parameter (ParamIdPair m_famParamId/m_elemPropId in the
    # R record) is driven by that family parameter: Revit-made twins on real 2024 families kept the old end in 5/5 such cases (Revit re-derives it), while this tool
    # stored the new value and judge1 passed it (open does not regenerate). The 3 real edits without any ParamIdPair matched Revit's own result. Refuse associated extrusions.
    if not _allow_assoc: check_assoc(s, log, yr)
    rc_ = referrer_classes(s, eid)
    for k_, n_ in (_allow_classes or {}).items():      # rfa_set_label_param: the one Alignment it rewrites in the same session (exact count required)
        if rc_.get(k_) != n_: raise SE.Refused('expected %d %s referrer(s), found %s' % (n_, k_, dict(rc_)))
        del rc_[k_]
    if set(rc_) - REFERRER_OK: raise SE.Refused('the extrusion is referenced by %s (constraints such as locked alignments): Revit re-applies them on regeneration, this tool cannot' % dict(rc_))
    if abs(new - e0) < 1e-12: raise SE.Refused('new end offset %r equals the current one: nothing to change (a no-op edit would still re-store the end slots 1 ulp away from the source)' % new)
    nb = None
    if len(dbl) == 2 and abs(struct.unpack('<d', s.J.get(dbl[0][2], 8))[0] - e0) < 1e-12:
        st_ = struct.unpack('<d', s.J.get(dbl[1][2], 8))[0]
        if new <= st_ + 1e-9: raise SE.Refused('new end offset %r is not above the start offset %r (zero or negative depth)' % (new, st_))
    # c6x-opusfams 2026-12-02 (item 75): Revit stores the GEOMETRY (Z item end slots, header Outline z max) as geometry start + depth, depth = parameter end -
    # parameter start, in doubles; the R record keeps the parameter value. Material twins (start 0.4: 1.7 -> 1.8) store 1.7999999999999998 and depth 1.4;
    # writing 1.8 / 1.8-0.3999999999999999 left 1-ulp differences that a record-only compare missed. The source must reproduce under the same arithmetic.
    eo_ = 72 if W == 8 else 68; gs_ = struct.unpack_from('<d', body, eo_ - 24)[0]
    if len(dbl) == 2 and abs(struct.unpack('<d', s.J.get(dbl[0][2], 8))[0] - e0) < 1e-12:
        pe0_ = struct.unpack('<d', s.J.get(dbl[0][2], 8))[0]; ps_ = struct.unpack('<d', s.J.get(dbl[1][2], 8))[0]
        if gs_ + (pe0_ - ps_) != e0: raise SE.Refused('stored end geometry %r is not geometry start %r + (end %r - start %r): unmeasured arithmetic' % (e0, gs_, pe0_, ps_))
        d_new = new - ps_; g_new = gs_ + d_new
    elif gs_ == 0.0:
        d_new = None; g_new = new      # start 0, no start parameter: geometry = parameter value exactly
    else: raise SE.Refused('start parameter not found and geometry start %r is not 0: the geometry arithmetic cannot be reproduced' % gs_)
    if (len(body), W) in POS_SLOTS:
        e_slot = struct.unpack_from('<d', body, POS_SLOTS[(len(body), W)][0][0])[0]; d_slot = struct.unpack_from('<d', body, POS_SLOTS[(len(body), W)][1][0])[0]
        if e_slot == e0 and abs(d_slot - (e0 - gs_)) < 1e-9:
            try: nb, n = patch_body_pos(body, W, g_new, d_new if d_new is not None else g_new - gs_)
            except SE.Refused: nb = None      # fall back to guarded value matching
    if nb is None and len(body) == 3060 and W == 8:
        try: nb, n = patch_body(body, g_new, d_new)
        except SE.Refused: nb = None      # e.g. a void extrusion (8 slots 32 B later): fall back to guarded value matching with the same slot count
    if nb is None:
        ends = [k for k, l in enumerate(dbl) if abs(struct.unpack('<d', s.J.get(l[2], 8))[0] - e0) < 1e-12]
        if len(ends) != 1 or ends[0] + 1 >= len(dbl) or len(dbl) != 2: raise SE.Refused('R record does not hold exactly (end, start) ParamValueDouble pair')
        nb, n = patch_body_generic(body, g_new, struct.unpack('<d', s.J.get(dbl[ends[0] + 1][2], 8))[0], W, d_new)
        if len(body) == 3060 and n != 31: raise SE.Refused('3060-byte Z item with %d matching slots (measured 31)' % n)
        # collision guard: E or E-start anywhere in the partition OUTSIDE this element's Z item / header / R record (e.g. sketch curve coordinates) means value matching cannot be trusted
        st0 = struct.unpack('<d', s.J.get(dbl[ends[0] + 1][2], 8))[0]; pats = [struct.pack('<d', e0), struct.pack('<d', e0 - st0)]
        spans = [(zk, zk + W + 8 + L), (T['_hk'], T['_hk'] + len(T['hdr'])), (i, q)] + list(_own_spans)      # _own_spans: records the caller rewrites by field in the same session (rfa_set_label_param)
        for pt, offs in SE.occurrences(s.sp, pats).items():
            out = [o for o in offs if not any(a <= o < b for a, b in spans)]
            if out: raise SE.Refused('the old end offset / end-start value also occurs %d time(s) outside this extrusion (e.g. profile coordinates): value matching is ambiguous' % len(out))
    # c6x-opusfams 2026-11-26 (item 34): the Z flag byte (offset 159 in the 3060-byte layout) is extrusion STATE that Revit rewrites and this tool does not:
    # Revit 2024 pairs: 0x04 iff start + end < 0 (cross -0.5/0.2 -> 1.5: 0x04 -> 0x00; neg -2/-1 -> -0.3 stays 0x04), 0x01 at a large depth (0.4/1.7 -> 10.0: 0x00 -> 0x01, rule unknown).
    # Refuse an edit that flips the sign of start + end (the tool would keep a stale 0x04 bit); the 0x01 bit is item 35 (Revit-made twins of real edits)
    if len(dbl) == 2 and abs(struct.unpack('<d', s.J.get(dbl[0][2], 8))[0] - e0) < 1e-12: st_s = struct.unpack('<d', s.J.get(dbl[1][2], 8))[0]
    elif len(body) == 3060 and W == 8: st_s = e0 - struct.unpack_from('<d', body, 837)[0]
    else: raise SE.Refused('start offset not found in the R record (needed for the Z flag sign rule)')
    # c6x-opusfams 2026-12-02: bytes 156..159 of the 3060-byte Z item are a state word Revit rewrites with the depth and this tool does not. Revit-made twins:
    # 3x5 profile (word 0x00001000), start 0.4: depth 0.6/1.3/2.9 -> top byte 0x00, 3.6/4.6/5.1/5.6 -> 0x08, 7.6/9.6 -> 0x01; 2x2 (depth 2.5) and 1.7x1.3
    # (depth 2.9) profiles keep word 0 although deeper than their profile; triangle/circle/hexagon pairs up to depth 2.9 byte-equal. No extent ratio fits all
    # three rectangles, so admit only the measured envelope: old and new depth <= 2.9 ft (largest depth where every Revit-made pair kept the word), and a source
    # word without the 0x08/0x01 bits. The Z body opens with the bounding box (min xyz, max xyz ending at the end offset, stored twice) in every measured layout.
    eo = 72 if W == 8 else 68
    bb = [struct.unpack_from('<d', body, o)[0] for o in range(eo - 40, eo + 56, 8)]
    if bb[:6] != bb[6:] or bb[5] != e0: raise SE.Refused('Z item does not open with the measured bounding box (min xyz, max xyz, twice)')
    d0, d1 = e0 - bb[2], new - bb[2]
    # 2026-12-02 (item 38f): the Z state byte follows a loose-grid model of [start, end] (zstate_model, pre-registered falsification 11/11 + cell-index refinement,
    # 119 Revit-saved points). Write it when the model is defined for source and result; where the byte offset is measured (3060 W8: 159, 2924 W4: 139) the model
    # must reproduce the source byte; for other layouts the byte must not change. Replaces the sign-flip, depth, segment and clear-word refusals.
    if new <= bb[2] + 1e-9: raise SE.Refused('new end offset %r is not above the start %r' % (new, bb[2]))
    zs0, zs1 = zstate_model(bb[2], e0), zstate_model(bb[2], new)
    if zs0 is None or zs1 is None: raise SE.Refused('start %r, end %r -> %r: outside the measured Z state model (level-up, unmeasured cell, or within 1e-6 of a cell edge)' % (bb[2], e0, new))
    fo = zstate_offset(body, W)
    if zs1 != zs0 and str(yr) not in ZSTATE_WRITE_YEARS: raise SE.Refused('Z state byte would change (0x%02x -> 0x%02x): byte-changing edits are proven by Revit sweeps/twins only in %s' % (zs0, zs1, '/'.join(sorted(ZSTATE_WRITE_YEARS))))
    if fo is None and zs1 != zs0: raise SE.Refused('Z state byte would change (0x%02x -> 0x%02x) but its offset is not measured for this %d-byte layout' % (zs0, zs1, len(body)))
    if fo is not None:
        if body[fo] != zs0: raise SE.Refused('Z state byte 0x%02x does not match the model 0x%02x for the source' % (body[fo], zs0))
        nb = bytearray(nb); nb[fo] = zs1; nb = bytes(nb)
    # (2) element header: exactly one unaligned double equal to the old end offset, no stamp in the header
    hdr = T['hdr']; hh = [o for o in range(len(hdr) - 7) if abs(struct.unpack_from('<d', hdr, o)[0] - e0) < 1e-12 and struct.unpack_from('<d', hdr, o)[0] != 0.0]
    if len(hh) > 1 and _hdr_by_field:      # rfa_set_label_param (Revit 2024 twin ld_b -> ld_bc): the slot is the z max of ElementHeader Outline.m_minmax; a box x/y max equal to the end stays
        ol = [l for l in T['hlog'] if l[0] == 'Outline.m_minmax' and l[2] - l[1] == 48]
        if len(ol) == 1 and ol[0][1] + 40 in hh and all(o in (ol[0][1] + 24, ol[0][1] + 32, ol[0][1] + 40) for o in hh): hh = [ol[0][1] + 40]
    if len(hh) != 1: raise SE.Refused('element header holds %d slots equal to the old end offset %r (expected exactly 1)' % (len(hh), e0))
    # (3) R record: exactly one ParamValueDouble.m_value equal to the old end offset (what the Revit API reads back)
    pv = [l for l in log if l[1] == 'ParamValueDouble.m_value' and l[3] - l[2] == 8 and abs(struct.unpack('<d', s.J.get(l[2], 8))[0] - e0) < 1e-12]
    if len(pv) != 1 or pv[0][3] - pv[0][2] != 8: raise SE.Refused('R record holds %d ParamValueDouble slots equal to the old end offset (expected exactly 1)' % len(pv))
    s._spans(zk + W + 8, body, nb, 'extrusion end')
    s._replace(zk + W, 4, struct.pack('<I', zlib.adler32(nb) & 0xffffffff), 'z stamp')
    s._replace(T['_hk'] + hh[0], 8, struct.pack('<d', g_new), 'header end offset (geometry)')
    s._modify(i, q, r, [(pv[0][2], 8, struct.pack('<d', new))], 'R end offset')
    return e0, n


def main(a, _allow_assoc=False, _session_hook=None):
    """_allow_assoc/_session_hook: used by rfa_set_driving_param.py (the driving family parameter is patched in the same session; c6x-opusfams 2026-12-02 item 44)."""
    try: src, dst, eid, new = a[0], a[1], int(a[2]), float(a[3])
    except ValueError as e: print('refused: bad EID / NEW_END argument (%s)' % e); return 2
    if new != 0.0 and abs(new) < 1e-9: print('refused: new end offset %r is a denormal-scale value' % new); return 2
    if not (-1e4 < new < 1e4): print('refused: new end offset %r is not a finite value within +-1e4 ft' % new); return 2
    if os.path.exists(dst): print('refused: output exists'); return 2
    try:
        yr = SE.file_version(src)
        if str(yr) not in YEARS: raise SE.Refused('Revit year %r: the slot layout was measured on Revit %s files only' % (yr, '/'.join(sorted(YEARS))))
        s = SE.Session(src)
        e0, n = patch_end(s, eid, new, yr, _allow_assoc)
        if _session_hook is not None: _session_hook(s, e0, new)
        s.write(dst, mode='fit' if int(yr) >= 2024 else 'auto')      # pre-2024: segedit allows only the shift layout (fit outputs failed to open in Revit 2020)
    except SE.Refused as e:
        print('refused:', e); return 2
    except Exception as e:      # unreadable / not an OLE file etc.: clean refusal, nothing written
        print('refused: input could not be read (%s: %s)' % (type(e).__name__, str(e)[:80])); return 2
    print('ok: %d Z slots + header + R value patched -> %s' % (n, dst)); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if len(sys.argv) == 5 else print(__doc__) or 2)
