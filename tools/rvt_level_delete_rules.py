"""Level DELETE survivor rules, decoded from the Revit twin opm_lvldel26 (Construction 2026 template, level 5855; c1x-opusmoves 2026-11-23).
Revit removes the level, its plan view + view-owned set and its SketchGrid, and rewrites three kinds of survivors:
  A ExtentElem of a section/elevation view: the m_idExtents pair of the level, its DatumPlaneRec and its Leader are removed, the count drops by 1
  B PlanViewRange2 of a plan view: depth-plane slots naming the level are re-pointed to the view's own level, offset += elev(level) - elev(view level)
  C SketchPlane on OnDatumPlaneRef(level): becomes DummyPlaneRef with a Plane object built from the sketch plane's own m_oTrf
  E DBViewPlan underlay on the level: m_underlayBottom/m_underlayTop -> +/-999999999.9999999 (Revit's exact bytes), m_idUnderlayLevel and
    m_idUnderlayTopLevel -> -1 (twin opm_lvldel26_355, view 2608; top level 2607 survives and is cleared too); top-only underlay on the level is refused
  D SunAndShadowSettings.m_idLevel == level: set to -1 (InvalidElementId), same length (twin opm_lvldel26_5943, 15 sun settings, level 5943);
    a view-owned one (m_ownerDBViewId set) also gets Element.m_designOptionId -1 -> -4 (twin opm_lvldel26_355, 13 records)
Each function returns (record bytes, [(offset, n, new_bytes)]) for rvtedit._rec_edit; byte-exact against Revit's own records apart from the header stamp.
"""
import sys, os, struct
sys.path[:0]=[os.path.expanduser('~/rvt-research/write-lab'),os.path.expanduser('~/rvt-research/edit-lab'),os.path.expanduser('~/rvt-research')]
import rvtgen
def rule_a_spans(g, e, lv, w=8):
    """(rel_offset, n, new_bytes) edits that drop level lv from ExtentElem e: count-1, pair k, DatumPlaneRec k, its Leader"""
    L = g.e.trace(e)[3]; rec = bytes(g.template(e)['rec'])
    firsts = [l for l in L if l[1] == 'std::pair< ElementId, ExtentDataProxy >.first']
    P = struct.pack('<Q' if w == 8 else '<I', lv); hits = [s for s in range(len(rec) - w) if rec[s:s+w] == P]
    k = [i for i, l in enumerate(firsts) if l[4] == 'EID(%d)' % lv]
    if len(k) != 1 or len(hits) != 1: raise ValueError('layout')
    k = k[0]; sh = firsts[k][2] - hits[0]; R = lambda a: a - sh
    ie = [l for l in L if l[1] == 'ExtentElem.m_idExtents'][0]
    sec = [l for l in L if l[1] == 'std::pair< ElementId, ExtentDataProxy >.second']
    d0 = [l for l in L if l[1] == 'DatumPlaneRec.m_freeEnd']; d1 = [l for l in L if l[1] == 'DatumPlaneRec.m_pFreeEndLeader']; pl = [l for l in L if l[1] == 'DatumPlaneRec.m_pLeader']
    l0 = [l for l in L if l[1] == 'Leader.m_end']; l1 = [l for l in L if l[1] == 'Leader.m_bStraight']
    if not (len(d0) == len(d1) == len(pl) == len(firsts) and len(l0) == len(l1)): raise ValueError('counts %d %d %d %d %d' % (len(firsts), len(d0), len(pl), len(l0), len(l1)))
    has = [p[4] != 'None' for p in pl]; li = sum(has[:k]) if has[k] else None
    if sum(has) != len(l0): raise ValueError('leaders')
    c = R(ie[2]); n = struct.unpack_from('<I', rec, c)[0]; assert n == len(firsts)
    ed = [(c, 4, struct.pack('<I', n - 1)), (R(firsts[k][2]), R(sec[k][3]) - R(firsts[k][2]), b''), (R(d0[k][2]), R(d1[k][3]) - R(d0[k][2]), b'')]
    if li is not None: ed.append((R(l0[li][2]), R(l1[li][3]) - R(l0[li][2]), b''))
    return rec, ed
def apply(rec, ed):
    out = bytearray(rec)
    for o, n, b in sorted(ed, reverse=True): out[o:o+n] = b
    return bytes(out)
def rule_b_spans(g, e, lv, view_level, elev, w=8):
    """PlanViewRange2 of view e: slots naming lv -> view_level, offset += elev[lv] - elev[view_level] (absolute height kept)"""
    L = g.e.trace(e)[3]; rec = bytes(g.template(e)['rec'])
    ids = [l for l in L if l[1] in ('PlanViewRange2.m_viewDepthPlaneLevelIds', 'PlanViewRange2.m_levelIds')]      # 2021/2022 schema names: m_levelIds / m_offsets (same layout)
    offs = [l for l in L if l[1] in ('PlanViewRange2.m_viewDepthPlaneOffsets', 'PlanViewRange2.m_offsets')]
    if len(ids) != 1 or len(offs) != 1: raise ValueError('PlanViewRange2 fields %d %d' % (len(ids), len(offs)))
    ids, offs = ids[0], offs[0]
    sh = g.e.trace(e)[1]; n = (offs[3] - offs[2]) // 8
    if n != (ids[3] - ids[2]) // w or (ids[3] - ids[2]) % w: raise ValueError("slots")
    Q = '<Q' if w == 8 else '<I'
    R = lambda a: a - sh; io, oo = R(ids[2]), R(offs[2]); ed = []
    for j in range(n):
        if struct.unpack_from(Q, rec, io + w * j)[0] == lv:
            ed.append((io + w * j, w, struct.pack(Q, view_level)))
            ed.append((oo + 8 * j, 8, struct.pack('<d', struct.unpack_from('<d', rec, oo + 8 * j)[0] + elev[lv] - elev[view_level])))
    return rec, ed

def rule_c_spans(g, e, lv, w=8):
    """SketchPlane e on OnDatumPlaneRef(lv) -> DummyPlaneRef with a Plane built from the sketch plane's own m_oTrf (Revit twin opm_lvldel26 11872)"""
    T = g.template(e); rec = bytes(T['rec']); lg = T['log']; S = getattr(g.e.m, 'sch', None) or g.e.sch
    f = lambda n: [(o, e2) for nm, o, e2, v in lg if nm == n]
    pr = f('SketchPlane.m_oPlaneRef'); assert len(pr) == 1 and pr[0][1] - pr[0][0] == 6
    if S.name(struct.unpack_from('<H', rec, pr[0][0] + 4)[0]) != 'OnDatumPlaneRef': raise ValueError('not on a datum plane')
    v0 = f('OneElementMovablePlaneRef.m_vecInPlane'); mi = f('OneElementMovablePlaneRef.m_mirror'); dp = f('OneElementMovablePlaneRef.m_datumPlaneId')
    assert len(v0) == len(mi) == len(dp) == 1 and dp[0][1] - dp[0][0] == w and struct.unpack_from('<Q' if w == 8 else '<I', rec, dp[0][0])[0] == lv
    m3 = f('Trf.m_3x3'); mo = f('Trf.m_or'); assert len(m3) == len(mo) == 1
    R = struct.unpack_from('<9d', rec, m3[0][0]); O = struct.unpack_from('<3d', rec, mo[0][0])
    refs = [int(x) for x in __import__('re').findall(r"'(?:ref|handle)': (\d+)", str(g.e.trace(e)[2]) + str([v for *_, v in lg])) if int(x) < 2**31]
    h = 3      # next shared-object handle: doc=1, elem=2 in every SketchPlane seen; refuse otherwise
    if any(r >= 3 for r in refs): raise ValueError('handles %s' % sorted(set(refs)))
    tag = lambda n: struct.pack('<H', S.by[n] + 12)
    plane = struct.pack('<4d', 1.0, 1.0, 0.0, 0.0) + b'\x01' + struct.pack('<3d', *O) + struct.pack('<3d', *R[0:3]) + struct.pack('<3d', *R[3:6])
    return rec, [(pr[0][0] + 4, 2, tag('DummyPlaneRef')), (v0[0][0], mi[0][1] - v0[0][0], struct.pack('<I', h) + tag('Plane')), (len(rec), 0, plane)]

def rule_d_spans(g, e, lv, w=8):
    """SunAndShadowSettings e whose m_idLevel is lv -> -1 (Revit twin opm_lvldel26_5943: 15 records, nothing else in them changes)"""
    T = g.template(e); rec = bytes(T['rec'])
    f = [(o, e2) for nm, o, e2, v in T['log'] if nm == 'SunAndShadowSettings.m_idLevel']
    if len(f) != 1 or f[0][1] - f[0][0] != w or struct.unpack_from('<Q' if w == 8 else '<I', rec, f[0][0])[0] != lv: raise ValueError('m_idLevel layout')
    ed = [(f[0][0], w, struct.pack('<q' if w == 8 else '<i', -1))]
    ow = [(o, e2) for nm, o, e2, v in T['log'] if nm == 'Element.m_ownerDBViewId']
    if len(ow) != 1 or ow[0][1] - ow[0][0] != w: raise ValueError('m_ownerDBViewId layout')
    if struct.unpack_from('<q' if w == 8 else '<i', rec, ow[0][0])[0] != -1:      # view-owned (<In-session, Lighting>): Revit also sets Element.m_designOptionId -1 -> -4 (twin opm_lvldel26_355: 13/13 owned, 0/2 free)
        do = [(o, e2) for nm, o, e2, v in T['log'] if nm == 'Element.m_designOptionId']
        if len(do) != 1 or do[0][1] - do[0][0] != w or struct.unpack_from('<q' if w == 8 else '<i', rec, do[0][0])[0] != -1: raise ValueError('owned sun settings: m_designOptionId not -1')
        ed.append((do[0][0], w, struct.pack('<q' if w == 8 else '<i', -4)))
    return rec, ed

def rule_f_spans(g, e, lv, new, w=8):
    """EnergyDataSettings e whose m_groundPlane is lv -> new = the LOWEST remaining Level id (Revit 2026 twins: opm_lvldel26_355 355 -> 2607;
    opm_gp26_5877 ground plane set to 5877 then 5877 deleted -> 355, which rules out 'next level up' 5855 and 'next below' 5913). The record's
    header m_deletion swaps lv for new the same way (twin 85321)."""
    T = g.template(e); rec = bytes(T['rec'])
    f = [(o, e2) for nm, o, e2, v in T['log'] if nm == 'EnergyDataSettings.m_groundPlane']
    if len(f) != 1 or f[0][1] - f[0][0] != w or struct.unpack_from('<Q' if w == 8 else '<I', rec, f[0][0])[0] != lv: raise ValueError('m_groundPlane layout')
    return rec, [(f[0][0], w, struct.pack('<q' if w == 8 else '<i', new))]

UL_BOTTOM, UL_TOP = bytes.fromhex('ffffffff64cdcd41'), bytes.fromhex('ffffffff64cdcdc1')      # Revit 2026 twin opm_lvldel26_355 view 2608
def rule_e_spans(g, e, lv, w=8):
    """DBViewPlan e whose underlay names lv -> underlay cleared as Revit does; [] when the underlay does not name lv"""
    T = g.template(e); rec = bytes(T['rec'])
    f = lambda n: [(o, e2) for nm, o, e2, v in T['log'] if nm == n]
    b, t, il, it = f('DBViewPlan.m_underlayBottom'), f('DBViewPlan.m_underlayTop'), f('DBViewPlan.m_idUnderlayLevel'), f('DBViewPlan.m_idUnderlayTopLevel')
    if not (len(b) == len(t) == len(il) == len(it) == 1) or il[0][1] - il[0][0] != w or it[0][1] - it[0][0] != w or b[0][1] - b[0][0] != 8: raise ValueError('underlay layout')
    Q = '<Q' if w == 8 else '<I'; u, ut = struct.unpack_from(Q, rec, il[0][0])[0], struct.unpack_from(Q, rec, it[0][0])[0]
    if u != lv:
        if ut == lv: raise ValueError('underlay top level only (not witnessed)')
        return rec, []
    m1 = struct.pack('<q' if w == 8 else '<i', -1)
    return rec, [(b[0][0], 8, UL_BOTTOM), (t[0][0], 8, UL_TOP), (il[0][0], w, m1), (it[0][0], w, m1)]
