"""Grids (plan views, sections) and levels (sections/elevations): datum line from the datum plane (DatumPlane.m_pSurface origin, xVec
along the line, envelope = extents along xVec / yVec), per-view extents from the view's ExtentElem, head symbols (type m_familyTagId)
with their labels at paper size (x view scale). Output prims in view coordinates (model feet)."""
import os, sys
import math
import numpy as np
from .reader import ob, path, INVALID
from . import gfx, gridhead


def fmt_elev(ft, imperial, f=None):
    if imperial:
        if f is not None and (os.environ.get('RVT_ELEVFMT', '1') == '1' or (abs(abs(ft) * 12 % 1.0 - 0.0) > 1e-6 and abs(abs(ft) * 12 % 1.0 - 1.0) > 1e-6)):       # the project length format (Snowdon '8'-1"', '0"', '-3'-5 1/2"'; 2020 samples '15' - 0"')
            try:
                from . import units
                return units.fmt_length(ft, {'m_bUseDefault': 1}, units.length_format(f))
            except Exception: pass
        sgn = '-' if ft < 0 else ''; ft = abs(ft); f = int(ft + 1e-9); inch = round(max(ft - f, 0.0) * 12, 2) + 0.0
        if inch >= 12: f += 1; inch = 0
        i = ('%g' % inch)
        return '%s%d\' - %s"' % (sgn, f, i)
    return '%d' % round(ft * 304.8)


def scope_box_governed(f, e):
    """a datum's per-view extent record whose m_dbViewId names a scope box (VolumeOfInterest): the datum follows the box, the record's 2D ends are
    stale (Snowdon Plumbing: grid 1 has 2D ends 41.1 / 42.8 / 45.3 / 50.2 / 55.7 ft in different plans, Revit draws every one to the box end 55.5).
    RVT_SCOPEBOX_GRIDEXT=0 disables."""
    if os.environ.get('RVT_SCOPEBOX_GRIDEXT', '1') != '1' or not e: return False
    r = f.rec(f.eid(e.get('m_dbViewId')))
    return r is not None and r.get('class') == 'VolumeOfInterest'


def scope_box_extend(uv0, uv1, offsets, scale):
    """a scope-box grid's plan line extended at both ends by the annotation offset (paper ft, default 1 in) x scale
    (Snowdon HVAC L3 1/8\": +8 ft each end = Revit's PDF to 0.1 pt)"""
    ext = max(offsets or [1 / 12.0]) * scale
    a = np.asarray(uv0, float); b = np.asarray(uv1, float); d = b - a; L = float(np.hypot(*d))
    if L <= 1e-9: return a, b
    return a - d / L * ext, b + d / L * ext


class Datums:
    def __init__(self, drawer):
        self.d = drawer; self.f = drawer.f; self.doc = drawer.doc

    def extents(self, vid):
        out = {}
        for r in self.f.recs('ExtentElem'):
            if self.f.eid(r['fields'].get('m_dbViewId')) != vid: continue
            for e in r['fields'].get('m_idExtents') or []:
                out[self.f.eid(e['first'])] = ob(path(e, 'second', 'm_oExtentData')) or {}
        return out

    @staticmethod
    def _meets_crop(v, uv0, uv1):
        """datum line meets the view's active crop region (2020 Residential 'typ. door head': levels above the 1:8 crop are not in Revit's DXF)"""
        from .compose import crop_rect_uv
        cr = crop_rect_uv(v)
        if cr is None: return True
        from shapely.geometry import LineString, box
        t_ = float(os.environ.get('RVT_DATUM_CROP_TOL', '0.02'))         # model feet: Snowdon P101 grid 8 (x 41.25) sits 0.008 ft right of the Block 37 crop (41.242) and Revit draws it there
        return LineString([tuple(uv0), tuple(uv1)]).intersects(box(cr[0] - t_, cr[1] - t_, cr[2] + t_, cr[3] + t_))

    @staticmethod
    def annotation_rect(v, scale):
        from .compose import crop_rect_uv
        cr = crop_rect_uv(v)
        if cr is None: return None
        off = (v.get('crop') or {}).get('annotation_offsets') or [0, 0, 0, 0]
        l, r_, t, b = [float(x or 0) * scale for x in off]
        return cr[0] - l, cr[1] - b, cr[2] + r_, cr[3] + t

    @staticmethod
    def _clip(a, b, rc):
        """Liang-Barsky clip of segment a-b to rect (u0, v0, u1, v1); keeps the a->b orientation; None when outside"""
        a = np.asarray(a, float); b = np.asarray(b, float); d = b - a; t0, t1 = 0.0, 1.0
        for p, q in ((-d[0], a[0] - rc[0]), (d[0], rc[2] - a[0]), (-d[1], a[1] - rc[1]), (d[1], rc[3] - a[1])):
            if abs(p) < 1e-12:
                if q < 0: return None
            else:
                t = q / p
                if p < 0: t0 = max(t0, t)
                else: t1 = min(t1, t)
        if t0 > t1: return None
        return a + d * t0, a + d * t1

    def draw(self, vid, v, elems, O, Mv, scale, res, imperial=False):
        prims = []
        d3_ = set()      # levels without per-view 2D ends (3D extents): clipped near the crop in compose (RVT_DATUM_CLIP3D)
        ext = self.extents(vid)
        Z = Mv[2]
        for eid in elems:
            r = self.f.rec(eid, ('Grid', 'Level'))
            if not r: continue
            fl = r['fields']; srf = ob(fl.get('m_pSurface')) or {}
            if not srf.get('m_origin'): continue
            uo_ = self.f.eid(fl.get('m_unplacedOwnerId'))
            if uo_ not in (None, INVALID, -1): continue
            cut_ = []                                                          # grid ends shortened by the crop clip (no head there)
            def _scoped_(eid=eid):
                try:
                    sb_ = ((self.d.fe.params().get(eid) or {}).get('params') or {}).get('Scope Box')
                    return isinstance(sb_, int) and sb_ not in (-1, INVALID)
                except Exception: return False                       # datum owned by another element (Snowdon Facades duplicate 'L3' levels): not an independent datum, Revit shows one L3
            o = np.asarray(srf['m_origin'], float); x = np.asarray(srf['m_xVec'], float); y = np.asarray(srf['m_yVec'], float)
            env = path(srf, 'm_Envelope', 'm_corners') or [[-50, -50], [50, 50]]
            (a0, b0), (a1, b1) = env
            n = np.cross(x, y)
            if v.get('kind') == '3d' and r['class'] == 'Level' and os.environ.get('RVT_3D_LEVELS', '1') == '1' and not (v.get('crop') or {}).get('proj_method') == 2:
                # 3D views draw a level as two edges of its datum plane envelope: those meeting at the corner farthest from the eye (Revit's Snowdon 'Structure Only': long dashed lines
                # along the building, magenta by the 'Levels - Building' filter)
                cs_ = [o + x * a0 + y * b0, o + x * a1 + y * b0, o + x * a1 + y * b1, o + x * a0 + y * b1]
                k_ = int(np.argmin([float((c_ - O) @ Z) for c_ in cs_]))
                cid = self.d.vis.info.info.get(eid, {}).get('cat', -2000240)
                ov_ = {}
                try:                                               # the view's filter / category / element overrides (Snowdon 'Levels - Building': magenta lines)
                    ev_ = self.d.vis.effective(v)
                    fv_, fo_ = self.d.fe.view_filters(ev_, eid, cid, (self.d.doc['categories'].get(cid) or {}).get('parent', INVALID)) if ev_.get('filters') else (True, [])
                    if not fv_: continue
                    ov_ = res.overrides(eid, cid, fo_, None)
                except Exception: ov_ = {}
                st = res.line(None, cid, 'proj', eid, annotation=True, ov=ov_)
                t = self.f.rec(self.f.eid(fl.get('m_attrId'))) or {'fields': {}}; tf = t['fields']
                lc = self.f.rec(self.f.eid((tf.get('m_lineAndTextAttr') or {}).get('m_categoryId'))); gsl = (lc or {}).get('fields', {}).get('m_gstyleIds') or []
                if gsl: st = res.line(self.f.eid(gsl[0]), cid, 'proj', eid, annotation=True, ov=ov_)
                cseg = self.f.eid(tf.get('m_categoryForCenterSegment'))
                if cseg not in (None, INVALID): st = dict(st, dash=res.line(None, cseg, 'proj', eid, annotation=True).get('dash'))
                for j_ in (1, 3):
                    q_ = cs_[(k_ + j_) % 4]
                    prims.append({'t': 'line', 'pts': [((cs_[k_] - O) @ Mv.T)[:2].tolist(), ((q_ - O) @ Mv.T)[:2].tolist()], 'style': st, 'elem': eid, 'layer': 'datum', 'part': 'line',
                                  'pts3': [cs_[k_].tolist(), q_.tolist()]})       # world feet: the viewer can place the level edge in model space (c8-vctl)
                continue
            # datum line in this view = intersection of the datum plane with the view plane: direction perpendicular to both normals
            dline = np.cross(n, Z)
            if np.linalg.norm(dline) < 1e-6: continue                   # datum plane parallel to the view: not shown
            if v.get('kind') == 'section' and abs(float(n @ Z)) / (np.linalg.norm(n) or 1.0) > 0.05: continue      # sections / elevations show only datum planes perpendicular to the view (Snowdon Structural: the 7.5 degree grid 598948 is absent from Revit's North / Longitudinal DXF, the 82 degree one from East)
            dline /= np.linalg.norm(dline)
            if v.get('kind') == 'section' and (v.get('crop') or {}).get('far_clip_active'):
                # datum planes are finite (envelope): with an active far clip only those that reach the view's depth slab are shown (Snowdon Facades Block 43 elevation:
                # the 'Block 39' levels end 24 ft in front of the 3 ft slab and are not in Revit's picture)
                try:
                    far = float(((v['crop'].get('bounds') or [[0, 0]] * 3)[2])[0]); tol = 0.5
                    cs = np.array([o + x * u + y * w for u in (a0, a1) for w in (b0, b1)])
                    sd = (cs - O) @ Z
                    if sd.max() < -far - tol or sd.min() > tol: continue
                except Exception: pass
            # parameterise along whichever datum axis is the line direction
            if abs(dline @ x) > abs(dline @ y): ax, lo, hi = x, a0, a1; on_x = True
            else: ax, lo, hi = y, b0, b1; on_x = False
            e = ext.get(eid) or {}
            if r['class'] == 'Level' and not (e.get('m_freeEnd') or e.get('m_bubbleEnd')): d3_.add(eid)
            if e and r['class'] == 'Grid' and v.get('kind') == 'plan' and scope_box_governed(self.f, e):
                e = {}          # extents governed by a scope box: the view's stored 2D ends are stale, Revit draws the box extents (Snowdon Plumbing P106 R1 / R2: heads at the box end, 15 ft past the 2D end)
            # per-view 2D extents (freeEnd/bubbleEnd) override the 3D extents when set (?)
            grid_ext = None
            if r['class'] == 'Grid' and e.get('m_freeEnd3d') is not None and (e.get('m_freeEnd3d') or e.get('m_bubbleEnd3d')):
                # grid extents are stored along -axis (free = -env hi, bubble = -env lo: Snowdon, Commercial); the view's own 2D ends
                # (m_freeEnd / m_bubbleEnd, set when the view trimmed the datum: Snowdon L2 lettered grids) win over the 3D ends
                f_, b_ = (e.get('m_freeEnd') or 0.0), (e.get('m_bubbleEnd') or 0.0)
                if not (f_ or b_): f_, b_ = e['m_freeEnd3d'], e['m_bubbleEnd3d']
                if v.get('kind') == 'section':
                    # sections / details: ends t run along the view's up (vertical grids) or right axis from the grid's own origin (P = o + D * t), an unset free
                    # end (0.0) is the 3D free end (Commercial 'Typical Wall Section' grid 1: bubble on top, line down to the crop)
                    Rw = np.asarray(v['right'], float); Uw = np.asarray(v['up'], float)
                    D = Rw if abs(ax @ Rw) > abs(ax @ Uw) else Uw
                    if not f_: f_ = e['m_freeEnd3d']
                    grid_ext = (o + D * b_, o + D * f_)
                else: grid_ext = (o - ax * b_, o - ax * f_)                    # bubble end, free end
                p0, p1 = grid_ext
            elif e.get('m_freeEnd3d') is not None and (e.get('m_freeEnd3d') or e.get('m_bubbleEnd3d')):
                lo, hi = e['m_freeEnd3d'], e['m_bubbleEnd3d']
                p0 = o + ax * lo; p1 = o + ax * hi
            else: p0 = o + ax * lo; p1 = o + ax * hi
            lvl_ext = None
            if r['class'] == 'Level' and v.get('kind') == 'section' and e and (e.get('m_freeEnd3d') is not None):
                # level extents in an elevation/section: ends t along the view's right axis from the level's own origin (P = o + right * t); bubble
                # end = right end, free end 0.0 = unset -> the 3D free end (Commercial: parapet levels have origin x 76.5 and stored ends -161.1/21.2
                # in the building section = Revit's -84.6..97.7, same as the Finished Floor line; north elevation mirrored)
                t_b = e.get('m_bubbleEnd') or e.get('m_bubbleEnd3d') or 0.0
                t_f = e.get('m_freeEnd') or e.get('m_freeEnd3d') or 0.0
                if e.get('m_bubbleEnd') and e.get('m_freeEnd') and e.get('m_bubbleEnd3d') and e.get('m_freeEnd3d') and e['m_bubbleEnd'] < e['m_freeEnd'] and e['m_bubbleEnd3d'] > e['m_freeEnd3d']:
                    t_b, t_f = e['m_bubbleEnd3d'], e['m_freeEnd3d']           # 2D ends stored with the head on the left while the 3D ends put it on the right (Snowdon Facades 'Block 37 - Parapet': Revit's head is on the right)
                # which ends are the view's own 2D ends (set per view) and which come from the 3D extents
                b2d_ = bool(e.get('m_bubbleEnd')) and t_b == e.get('m_bubbleEnd'); f2d_ = bool(e.get('m_freeEnd')) and t_f == e.get('m_freeEnd')
                if t_b or t_f:
                    Xr = Mv[0]
                    lvl_ext = (((o + Xr * t_b - O) @ Mv.T)[:2], ((o + Xr * t_f - O) @ Mv.T)[:2])
                    if not self._meets_crop(v, lvl_ext[0], lvl_ext[1]):
                        # the extents miss the crop region (1:24 detail): the level is still drawn across the crop, head at its right end
                        from .compose import crop_rect_uv
                        cr_ = crop_rect_uv(v)
                        if cr_ is not None:
                            m_ = 0.5 / 12 * (v.get('scale') or 100); vv = lvl_ext[0][1]
                            lvl_ext = (np.array([cr_[2] + m_, vv]), np.array([cr_[0] - m_, vv]))
            if lvl_ext is not None:
                uv_b, uv_f = lvl_ext
                from .compose import crop_rect_uv as _cru
                cr2 = _cru(v)
                if cr2 is not None and cr2[0] <= uv_b[0] <= cr2[2] and not (cr2[0] <= uv_f[0] <= cr2[2]):
                    uv_b, uv_f = uv_f, uv_b          # details: the bubble end lies inside the crop, the free end outside it: the head goes to the end outside (Commercial 1:8 / 1:24 wall details)
                elif cr2 is not None and (uv_b[0] > cr2[2] or uv_b[0] < cr2[0]) and (uv_f[0] > cr2[2] or uv_f[0] < cr2[0]) and abs(uv_b[1] - uv_f[1]) < 1e-6:
                    # both stored ends lie outside the crop (rst basic 'Section Wall': Level 2 -92.6 .. 89 ft in a 36 ft crop): Revit draws the line across the annotation crop region, head at the right end
                    ac3 = self.annotation_rect(v, scale)
                    if ac3 is not None:
                        right = uv_b[0] >= uv_f[0]
                        if not (min(uv_b[0], uv_f[0]) < ac3[0] and max(uv_b[0], uv_f[0]) > ac3[2]): ac3 = None
                    if ac3 is not None:
                        lo3, hi3 = max(min(uv_b[0], uv_f[0]), ac3[0]), min(max(uv_b[0], uv_f[0]), ac3[2])
                        if os.environ.get('RVT_LEVEL_KEEP2D', '1') == '1':
                            # an end stored as the view's own 2D end stays where it is; only ends taken from the 3D extents are clipped (2022 / 2023
                            # rst_basic S206 West elevation: 'Top of Parapet' / 'Roof Level' / 'Level Lower' bubble ends 2D at u 84.19, free ends 3D:
                            # Revit's line runs from the annotation crop edge -32.95 to 84.19, heads level with the other levels' heads)
                            k_hi = b2d_ if right else f2d_; k_lo = f2d_ if right else b2d_
                            if k_hi: hi3 = max(uv_b[0], uv_f[0])
                            if k_lo: lo3 = min(uv_b[0], uv_f[0])
                        if hi3 > lo3:
                            yy = uv_b[1]; ends = (np.array([hi3, yy]), np.array([lo3, yy]))
                            uv_b, uv_f = (ends if right else ends[::-1])
                p0 = o; p1 = o          # placeholders: uv set below
            if r['class'] == 'Level' and not e and v.get('kind') == 'section':
                # no per-view extents: Revit draws the level across the crop region plus about 1/2" of paper on each side
                # (2020 Residential building section DXF: 67.97 ft for a 63.59 ft crop at 1:48), head at the +x end
                from .compose import crop_rect_uv
                cr = crop_rect_uv(v)
                if cr:
                    m = 0.5 / 12 * (v.get('scale') or 100)
                    d2 = ((p1 - p0) @ Mv.T)[:2]; L = np.linalg.norm(d2)
                    if L > 1e-9 and abs(d2[1]) < 1e-6 * L:
                        u0 = ((p0 - O) @ Mv.T)[0]; k = (p1 - p0) / ((p1 - O) @ Mv.T - (p0 - O) @ Mv.T)[0]
                        ua, ub_ = sorted([u0, ((p1 - O) @ Mv.T)[0]])
                        ac_ = self.annotation_rect(v, scale)                           # the line spans crop + the annotation offsets (1" each side, active or not: rst basic section 1:50);
                        if ac_ is not None: cr = ac_; m = 0.0                           # the envelope may be shorter (Residential building section, Commercial Mezzanine)
                        lo_, hi_ = max(ua, cr[0] - m), min(ub_, cr[2] + m)         # clipped to the crop + 1/2" (the envelope may be shorter: Commercial Mezzanine)
                        if hi_ <= lo_: lo_, hi_ = cr[0] - m, cr[2] + m                # the envelope misses the crop: Revit still draws the level across it (Commercial Typical Wall Section, Mezzanine)
                        pa, pb = p0 + k * (lo_ - u0), p0 + k * (hi_ - u0)
                        p0, p1 = (pa, pb) if u0 <= ((p1 - O) @ Mv.T)[0] else (pb, pa)
            if r['class'] == 'Level':
                # level line: horizontal in the view at the level elevation; endpoints projected
                pass
            uv0 = ((p0 - O) @ Mv.T)[:2]; uv1 = ((p1 - O) @ Mv.T)[:2]
            if lvl_ext is not None: uv0, uv1 = uv_f, uv_b
            if r['class'] == 'Level' and lvl_ext is None and v.get('kind') == 'section' and uv0[0] > uv1[0]:
                # no stored bubble end: head at the right end (Commercial building section, West elevation levels) unless the datum's origin sits exactly at one envelope end
                # (Commercial Mezzanine, envelope u -45.2 .. 0): the head is there (left end in the North elevation and the wall section, right end in the building section)
                if not (abs(hi) < 1e-6 and abs(lo) > 1e-6 and os.environ.get('RVT_LVLHEAD') != 'right'): uv0, uv1 = uv1, uv0
            if r['class'] == 'Grid' and grid_ext is None and (v.get('kind') == 'plan' or (v.get('kind') == 'section' and not e and os.environ.get('RVT_SCOPEBOX_EXT_SECTION', '1') == '1')) and os.environ.get('RVT_SCOPEBOX_EXT', '1') == '1':      # sections too (Snowdon Plumbing P300 Rear Wall: grid 1..8 heads 1 in of paper past the box)
                # a grid governed by a scope box (its 3D extents = the box) runs past the box by the view's annotation offset x scale, like a datum
                # reaching a crop region (Revit 2024 PDF, Snowdon HVAC L3 at 1/8": grid lines 72.0 pt = 1 in on paper longer at BOTH ends than the box;
                # Structural L2, same offsets but no scope box: no extension). Measured at one scale only: 1 in on paper vs annotation offset not separable.
                try:
                    sb_ = ((self.d.fe.params().get(eid) or {}).get('params') or {}).get('Scope Box')
                    if isinstance(sb_, int) and sb_ not in (-1, INVALID):
                        uv0, uv1 = scope_box_extend(uv0, uv1, (v.get('crop') or {}).get('annotation_offsets'), scale)
                except Exception: pass
            if v.get('kind') in ('section', 'plan') and not self._meets_crop(v, uv0, uv1): continue      # outside an active crop: hidden
            if r['class'] == 'Grid' and grid_ext is None and v.get('kind') in ('plan', 'section'):
                # 3D-extent grid in a cropped view: drawn to the annotation crop region (crop + offsets x scale), the bubble moves there
                # (Snowdon L2: vertical grids end 8 ft outside the crop at 1:96, bubbles at the new ends)
                ac = self.annotation_rect(v, scale)
                if ac:
                    seg = self._clip(uv0, uv1, ac)
                    if seg is None: continue
                    if os.environ.get('RVT_GRID_CLIPHEAD', '1') == '1' and v.get('kind') == 'plan' and _scoped_():
                        # a scope-box grid's extents are locked to its box: an end the crop really cuts short gets no head (Revit 2024 Snowdon P101:
                        # grids A-E, scope box 1411098, run through three side-by-side plan viewports; only the grid's own end, box + annotation offset,
                        # in the right-hand view carries a head). Grids without a scope box keep the head pulled in to the crop (Structural S101 / S102)
                        # Only a cut that lands inside the box itself counts: a crop that trims the grid within the box + offset extension keeps the head
                        # at the crop (Revit 2024 Snowdon P106 roof plans: grids 1-9 trimmed 4.6 ft of the 8 ft extension, heads drawn at the crop in both views)
                        lim_ = 0.5
                        if os.environ.get('RVT_GRID_CLIPHEAD_INBOX', '1') == '1':
                            lim_ = max(lim_, max((v.get('crop') or {}).get('annotation_offsets') or [1 / 12.0]) * scale + 0.02)
                        for q_, p_ in ((seg[0], uv0), (seg[1], uv1)):
                            if float(np.linalg.norm(np.asarray(q_) - np.asarray(p_))) > lim_: cut_.append(np.asarray(q_, float))
                    uv0, uv1 = seg
            cid = self.d.vis.info.info.get(eid, {}).get('cat', -2000220)
            try: ov_ = res.overrides(eid, cid, [], None)      # view category / element overrides (officeC: Grids halftone -> grey 0xAA lines and heads)
            except Exception: ov_ = {}
            st = res.line(None, cid, 'proj', eid, annotation=True, ov=ov_)
            t = self.f.rec(self.f.eid(fl.get('m_attrId'))) or {'fields': {}}
            tf = t['fields']
            if r['class'] == 'Level':                      # level line style of the type (LevelAttributes.m_lineAndTextAttr category -> graphic style: 'Center' dash-dot in Revit's Residential / Commercial / rst basic pictures)
                lc = self.f.rec(self.f.eid((tf.get('m_lineAndTextAttr') or {}).get('m_categoryId')))
                gsl = (lc or {}).get('fields', {}).get('m_gstyleIds') or []
                if gsl: st = res.line(self.f.eid(gsl[0]), cid, 'proj', eid, annotation=True, ov=ov_)
            if r['class'] == 'Grid' and os.environ.get('RVT_GRID_TYPESTYLE', '1') == '1' and not tf.get('m_centerSegmentStyle'):
                # grid type without a custom centre segment: the whole line takes the type's line style (GridAttributes.m_lineAndTextAttr category: Snowdon 'Str_Grid' pen 3 dash-dot,
                # Revit's PDF draws every grid dash at 0.203 mm where the Grid category's object style is pen 1)
                gc_ = self.f.rec(self.f.eid((tf.get('m_lineAndTextAttr') or {}).get('m_categoryId')))
                gsl_ = (gc_ or {}).get('fields', {}).get('m_gstyleIds') or []
                if gsl_: st = res.line(self.f.eid(gsl_[0]), cid, 'proj', eid, annotation=True, ov=ov_)
            cseg = self.f.eid(tf.get('m_categoryForCenterSegment'))
            whole_ = r['class'] == 'Grid' and os.environ.get('RVT_GRID_TYPESTYLE', '1') == '1' and not tf.get('m_centerSegmentStyle')
            if cseg not in (None, INVALID) and not (whole_ and st.get('dash')):
                st2 = res.line(None, cseg, 'proj', eid, annotation=True)
                st = dict(st, dash=st2.get('dash'))
            prims.append({'t': 'line', 'pts': [uv0.tolist(), uv1.tolist()], 'style': st, 'elem': eid, 'layer': 'datum', 'part': 'line'})
            # heads
            name = fl.get('m_text') or ''
            vals = {'Name': name, 'Elevation': fmt_elev(float(o[2]), imperial, self.f)}
            ends = []
            # bubble at end 1 (envelope low end, verified against Revit's S101 export); per-view ExtentElem m_endBubbleOverrides bit 0 adds end 2
            hd_ = None
            if os.environ.get('RVT_GRIDHEAD_DIR', '1') == '1':
                n_ = np.cross(x, y); nn_ = float(np.linalg.norm(n_))
                if nn_ > 1e-9 and abs(n_[2]) / nn_ < 0.1:               # vertical datum plane: head end = surface normal x up (xVec x yVec flips with yVec / xVec -z in 2026 files)
                    hw_ = np.cross(n_ / nn_, [0.0, 0.0, 1.0]); hd_ = (Mv @ hw_)[:2]
            uv0, uv1 = gridhead.order_ends(uv0, uv1, r['class'], v.get('kind'), grid_ext is not None, bool(e), on_x, float(x[2]), os.environ.get('RVT_GRIDNORTH') == '1', os.environ.get('RVT_GRIDXFLIP', '1') == '1', hd_)
            if os.environ.get('RVT_GRID_DBG'): print('GRIDDBG', eid, repr(name), 'on_x', on_x, 'ext', {k: (round(x_, 2) if isinstance(x_, float) else x_) for k, x_ in e.items() if k in ('m_freeEnd', 'm_bubbleEnd', 'm_freeEnd3d', 'm_bubbleEnd3d', 'm_endBubbleOverrides')}, 'uv0', np.round(uv0, 2).tolist(), 'uv1', np.round(uv1, 2).tolist(), 'grid_ext', grid_ext is not None, file=sys.stderr)
            ends = [(uv0, uv0 - uv1)]
            if cut_: ends = [(p_, d_) for p_, d_ in ends if not any(float(np.linalg.norm(np.asarray(p_) - c_)) < 1e-6 for c_ in cut_)]
            if (e.get('m_endBubbleOverrides') or 0) & 1 and not any(float(np.linalg.norm(np.asarray(uv1) - c_)) < 1e-6 for c_ in cut_): ends.append((uv1, uv1 - uv0))
            if r['class'] == 'Level': ends = gridhead.level_head_ends(uv0, uv1, e.get('m_endBubbleOverrides'), os.environ.get('RVT_LEVEL_BUBBLE_BITS', '1') == '1')      # per-view head ends (P303: left / none / right in three riser views)
            # head leader (ExtentElem.m_pLeader at the bubble end, m_pFreeEndLeader at the free end): the datum line runs end -> elbow -> anchor and the head sits at the anchor
            # (2026 rosetta level 'B.O. Footing': jog before the head)
            for key, bub in (('m_pLeader', True), ('m_pFreeEndLeader', False)):
                ld = ob(e.get(key)) if e.get(key) else None
                if not ld or not ld.get('m_anchor') or not ld.get('m_elbow') or not ld.get('m_end'): continue
                if v.get('kind') not in ('section', 'plan'): continue
                ptw = [np.asarray(ld[k_], float) for k_ in ('m_end', 'm_elbow', 'm_anchor')]
                q = [((p_ - O) @ Mv.T)[:2] for p_ in ptw]
                end_pt = uv1 if (r['class'] == 'Level' or not bub) else uv0
                if not bub: end_pt = uv0 if r['class'] == 'Level' else uv1
                if np.linalg.norm(np.asarray([q[2][0], end_pt[1]]) - end_pt) > 0.05 * max(np.linalg.norm(uv1 - uv0), 1.0) or abs(q[2][0] - end_pt[0]) > 0.05 * max(np.linalg.norm(uv1 - uv0), 1.0): continue        # the anchor is where the bubble end was: leader belongs to the other end / is stale otherwise
                if os.environ.get('RVT_LEADER_SOLID', '1') == '1':
                    # the leader (end -> elbow -> anchor) prints continuous: Revit 2020 rst_basic 'Section Wall' Level 2 / Ceiling are dashed up to the
                    # jog and solid from the jog to the head; the level's line pattern applies to the datum line only
                    prims[-1]['pts'] = [(uv0 if end_pt is uv1 else uv1).tolist(), q[0].tolist()]
                    prims.append(dict(prims[-1], pts=[q[0].tolist(), q[1].tolist(), q[2].tolist()], style=dict(prims[-1]['style'], dash=None), part='leader'))
                else: prims[-1]['pts'] = [(uv0 if end_pt is uv1 else uv1).tolist(), q[0].tolist(), q[1].tolist(), q[2].tolist()]
                if bub:
                    dd = q[2] - q[1]
                    ends = [(q[2], dd)] + ([(uv1, uv1 - uv0)] if (e.get('m_endBubbleOverrides') or 0) & 1 and r['class'] != 'Level' else [])
                    if r['class'] == 'Level' and os.environ.get('RVT_LEVEL_BUBBLE_BITS', '1') == '1':      # the leader moves the default head; bit 3 still hides it, bit 0 still adds the free end
                        b_ = int(e.get('m_endBubbleOverrides') or 0); ends = ([] if b_ & 8 else [(q[2], dd)]) + ([(uv0, uv0 - uv1)] if b_ & 1 else [])
            sym = self.f.eid(tf.get('m_familyTagId'))
            gb = (self.f.g.res.get(sym) or {}).get('bbox') if sym not in (None, INVALID) else None
            rad = float(gb[1][1]) if gb else 0.0                 # grid head symbol: circle centred on its origin, radius = bbox max y
            for pt, d in ends:
                if sym in (None, INVALID): continue
                d = d / (np.linalg.norm(d) or 1)
                if r['class'] == 'Grid': pt = pt + d * rad * scale         # the line ends on the bubble's edge (Revit S101 export)
                # head family: +x along the outward line direction for levels, +y outward for grids (?)
                if r['class'] == 'Grid': R = np.array([[d[1], d[0], 0], [-d[0], d[1], 0], [0, 0, 1]]).T * 0 + np.array([[-d[1], d[0], 0], [d[0], d[1], 0], [0, 0, 1]]).T
                else: R = np.array([[d[0], -d[1], 0], [d[1], d[0], 0], [0, 0, 1]])
                hp_ = self.head(sym, R * scale, np.array([pt[0], pt[1], 0.0]), vals, eid, res, scale, level=r['class'] == 'Level')
                if ov_.get('halftone'):                   # halftone grid / level category: head lines, fills and label print in the 2/3-to-white grey (officeC PDFs: 0xAA)
                    from .style import HALFTONE_MIX as H_
                    m_ = lambda c_: [int(round(a_ + (255 - a_) * H_)) for a_ in c_]
                    for q_ in hp_:
                        if q_['t'] == 'line' and isinstance(q_.get('style'), dict): q_['style'] = dict(q_['style'], rgb=m_(q_['style']['rgb']), halftone=True)
                        elif q_['t'] == 'fill': q_['color'] = m_(q_.get('color') or [0, 0, 0])
                        elif q_['t'] == 'text': q_['color'] = int(round(255 * H_)) * 0x010101       # BGR int, grey
                prims += hp_
        for p_ in prims:
            if p_.get('elem') in d3_: p_['datum3d'] = True
        return prims

    def _styleless_solid(self, p):
        """a head family's filled region stored without a graphics style but with the Solid fill pattern (2020-2023 rst_basic 'Level Head - Circle':
        two quadrant faces gs None, pattern 3 'Solid fill', colour 0x1000000) prints black in Revit; style-less fills without a solid pattern stay hidden"""
        if os.environ.get('RVT_HEAD_STYLELESS_FILL', '1') != '1' or p.get('gs') not in (None, -1): return False
        pat = self.doc['fill_patterns'].get(p.get('pattern')) if p.get('pattern') not in (None, -1) else None
        return bool(pat and pat.get('solid'))

    def head(self, sid, R, o, vals, eid, res, scale, level=False):
        out = []
        g = self.f.graphics(sid)
        if g and g.get('class') == 'GElement':
            col = gfx.Collector(self.f); coll = col.collect(g)
            for p in coll:
                if p['t'] == 'line' and p.get('gs') not in (None, -1) and self.d.drawable_gs(p['gs']):     # not the family's reference lines
                    pts = gfx.transform_pts(p['pts'], R, o)
                    out.append({'t': 'line', 'pts': [q[:2] for q in pts], 'style': res.line(p.get('gs'), None, 'proj', eid, annotation=True), 'gs': p.get('gs'), 'elem': eid, 'layer': 'datum'})
                elif p['t'] == 'fill' and p.get('loops') and ((p.get('gs') not in (None, -1) and self.d.drawable_gs(p['gs'])) or self._styleless_solid(p)):      # filled quadrants of the level head
                    c_ = p.get('color')
                    if not isinstance(c_, (list, tuple)): c_ = [c_ & 255, (c_ >> 8) & 255, (c_ >> 16) & 255] if isinstance(c_, int) and 0 <= c_ < 1 << 24 else [0, 0, 0]      # 0x1000000 = no colour set: black
                    out.append({'t': 'fill', 'loops': [[q[:2] for q in gfx.transform_pts(l, R, o)] for l in p['loops']], 'color': c_, 'elem': eid, 'layer': 'datum'})
            if level and not any(p['t'] == 'fill' for p in coll) and any(p['t'] == 'line' and p.get('gs') in (None, -1) for p in coll):
                # level head circle: cross through the centre and two black quadrants (NW, SE) - Revit's 'Level Head - Circle' (2020 Residential elevations);
                # the cross lines are the family's style-less lines, the fills are not stored in the symbol graphics
                circ = [p for p in coll if p['t'] == 'line' and p.get('gs') not in (None, -1) and len(p['pts']) > 8]
                if circ:
                    P = np.asarray([q[:2] for p in circ for q in p['pts']], float)
                    c0 = (P.min(0) + P.max(0)) / 2; rad = (P.max(0) - P.min(0)).max() / 2
                    st = res.line(circ[0].get('gs'), None, 'proj', eid, annotation=True)
                    for a, b in (((-rad, 0), (rad, 0)), ((0, -rad), (0, rad))):
                        pts = gfx.transform_pts([[c0[0] + a[0], c0[1] + a[1], 0.0], [c0[0] + b[0], c0[1] + b[1], 0.0]], R, o)
                        out.append({'t': 'line', 'pts': [q[:2] for q in pts], 'style': st, 'elem': eid, 'layer': 'datum'})
                    for a0, a1 in ((90, 180), (270, 360)):
                        th = np.radians(np.linspace(a0, a1, 13))
                        loop = [[c0[0], c0[1], 0.0]] + [[c0[0] + rad * np.cos(t), c0[1] + rad * np.sin(t), 0.0] for t in th] + [[c0[0], c0[1], 0.0]]
                        out.append({'t': 'fill', 'loops': [[q[:2] for q in gfx.transform_pts(loop, R, o)]], 'color': [0, 0, 0], 'elem': eid, 'layer': 'datum'})
        sym = self.d.dec.titleblock_symbol(sid)
        from .sheet import SheetComposer
        for lab in (sym or {}).get('labels', []):
            txt = ' '.join(str(vals.get(prm.get('name'), prm.get('sample') or '')) for prm in lab.get('params') or [])
            if os.environ.get('RVT_GRID_DBG'): print('GRIDLAB', eid, repr(txt), {k: (str(v)[:70]) for k, v in lab.items()}, file=sys.stderr)
            tt = self.doc['text_types'].get(lab['type']) or {}
            font = self.doc['fonts'].get(tt.get('font')) or {}
            if lab.get('width') and not lab.get('nowrap') and txt and ' ' in txt and os.environ.get('RVT_GRID_WRAP', '1') == '1':       # the head family's label width wraps long names (Facades 'Block 37 Left' -> three lines like Revit)
                from .viewdraw import wrap_text
                txt = wrap_text(txt, lab['width'] * scale, (font.get('size') or 0.0078) * scale / 0.72, font.get('name') or 'Arial', bool(tt.get('bold')))
            org = gfx.transform_pts([lab['origin']], R, o)[0]
            xd = (np.asarray(R, float) @ np.asarray(lab['base'], float))[:2]
            out.append({'t': 'text', 'text': txt, 'origin': org[:2], 'x': [1.0, 0.0], 'size': (font.get('size') or 0.0078) * scale,
                        'font': font.get('name') or 'Arial', 'halign': ({0: 2, 2: 0}.get(SheetComposer._halign(lab['flags'] or 0), 1) if (level and xd[0] < -0.5) else SheetComposer._halign(lab['flags'] or 0)),
                        'valign': SheetComposer._valign(lab['flags'] or 0), 'anchor': True, 'elem': eid, 'layer': 'text'})      # a head on the left end is mirrored: its text stays upright and reads to the right of the marker
        return out
