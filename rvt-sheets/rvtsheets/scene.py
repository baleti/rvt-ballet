"""Walk an element's saved graphics (channel 103) for ONE view: evaluate the node conditions for that view (direction, detail level,
cut plane), follow symbol instances with their transforms, and return world-space pieces:
  curves: [{'pts': [[x,y,z],...], 'gs': gstyle id, 'closed': bool, 'filled': bool}]
  solids: [{'geo': Geometry node dict, 'R': 3x3, 'o': origin, 'gs': gstyle id}]
  texts / fills (2D symbolic content) like gfx.Collector.
Condition semantics are hypotheses (see COND_RULES) checked against Revit's exports of the same views."""
import math
import os
import numpy as np
from .reader import ob
from . import gfx

I3 = np.eye(3)


class ViewCtx:
    """what the conditions need to know about the view"""
    def __init__(self, view_dir, detail=2, cut_origin=None, cut_normal=None, kind='plan', scale=100):
        self.dir = np.asarray(view_dir, float); self.dir /= np.linalg.norm(self.dir) or 1
        self.detail = detail or 2
        self.cut_o = None if cut_origin is None else np.asarray(cut_origin, float)
        self.cut_n = None if cut_normal is None else np.asarray(cut_normal, float)
        self.kind = kind; self.scale = scale


def _par(a, b, tol=1e-3):
    return abs(abs(float(np.dot(a, b))) - 1.0) < tol


def annotation_frame(R, view_dir, nomirror=True):
    """frame of a nested annotation in a plan: Revit keeps it flat in the view plane (maintain annotation orientation). A face hosted fixture on
    a wall (family z horizontal, Snowdon E010 devices) puts the symbol's x along the family x and its y along the face normal, both projected
    into the view plane; a family already facing the view keeps its own frame."""
    R = np.asarray(R, float); d = np.asarray(view_dir, float); d = d / (np.linalg.norm(d) or 1.0)
    cols = [R[:, i] / (np.linalg.norm(R[:, i]) or 1.0) for i in range(3)]
    if abs(float(cols[2] @ d)) > 1 - 1e-3: return R
    pr = lambda v: v - (v @ d) * d
    x = pr(cols[0]); y = pr(cols[2])
    if np.linalg.norm(x) < 1e-6: x = np.cross(y, d)
    if np.linalg.norm(y) < 1e-6: y = np.cross(d, x)
    x = x / np.linalg.norm(x); y = y - (y @ x) * x; y = y / (np.linalg.norm(y) or 1.0)
    # never mirrored in the view: y stays along the face normal and x turns so that x, y read like the view's right, up (rme 2022 / 2023
    # E201 / E301 'OS' switch labels: the projected family x gave a mirrored frame, text drawn 180 deg off, dx +-9; RVT_PRETAG_NOMIRROR)
    # (the view frame's Z = X x Y points at the viewer in plans; a reflected ceiling plan flips Z to -z with X, Y unchanged)
    t_ = -d if d[2] < -0.5 else d
    if nomirror and os.environ.get('RVT_PRETAG_NOMIRROR', '1') == '1' and float(np.cross(x, y) @ t_) < 0: x = -x
    return np.column_stack([x, y, np.cross(x, y)])


def readable_text(p, view_dir):
    """a text prim whose frame reads mirrored in the view (x cross y away from the viewer): x reversed about its box centre, so it reads
    left to right with the same up and the same box"""
    x = np.asarray(p.get('x') or [0, 0, 0], float); y = np.asarray(p.get('y') or [0, 0, 0], float); d = np.asarray(view_dir, float)
    t_ = -d if d[2] < -0.5 else d
    if p.get('origin') is None or not p.get('box') or float(np.cross(x, y) @ t_) >= 0: return p
    w, h = p['box']; o = np.asarray(p['origin'], float)
    q = dict(p); q['origin'] = (o + x * w).tolist(); q['x'] = (-x).tolist(); q['y'] = y.tolist()
    return q


def edge_arc_uv(uvs, tol=1e-6):
    """stored sample points of a curved B-rep edge (first, interior, last in the face's (u, v)) resampled as the circular arc they lie on, at
    gfx.ARC_SEG steps; None when the points are not on one circle with a monotonic sweep (splines, ellipses: keep Revit's samples). Revit stores
    a 90 degree bend as 3 interior points (22.5 degree chords) but prints the true arc (2026 Snowdon Structural S600 rebar details)"""
    P = np.asarray(uvs, float)[:, :2]
    if len(P) < 3: return None
    a, b, c = P[0], P[len(P) // 2], P[-1]
    d = 2.0 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12: return None
    aa, bb, cc = a @ a, b @ b, c @ c
    C = np.array([aa * (b[1] - c[1]) + bb * (c[1] - a[1]) + cc * (a[1] - b[1]), aa * (c[0] - b[0]) + bb * (a[0] - c[0]) + cc * (b[0] - a[0])]) / d
    r = np.linalg.norm(P - C, axis=1); R_ = float(r.mean())
    if not np.isfinite(R_) or R_ <= 0 or float(np.abs(r - R_).max()) > tol * max(1.0, R_): return None
    th = np.unwrap(np.arctan2(P[:, 1] - C[1], P[:, 0] - C[0])); dt = np.diff(th)
    if not (np.all(dt > 1e-9) or np.all(dt < -1e-9)) or abs(th[-1] - th[0]) > 2 * math.pi - 1e-6: return None
    n = max(2, int(math.ceil(abs(th[-1] - th[0]) / gfx.ARC_SEG)) + 1)
    if n <= len(P): return None
    out = [[C[0] + R_ * math.cos(t), C[1] + R_ * math.sin(t)] for t in np.linspace(th[0], th[-1], n)]
    out[0] = P[0].tolist(); out[-1] = P[-1].tolist()
    return out


class Walker:
    def __init__(self, f, ctx, max_depth=4):
        self.f = f; self.ctx = ctx; self.max_depth = max_depth
        self.unknown_conds = {}
        self._ctx_dir = None
        self.annotation_scale = False          # annotation instance transforms already carry the view scale (verified: m_3x3 = 4*I in a 1:4 drafting view)
        self.is_annotation = lambda eid: False
        self.invisible_gs = set()                                       # graphics styles of '<Invisible lines>'
        self.is_2d = lambda eid: self.ctx.kind == 'drafting'          # 2D content (detail items, annotation families): face fills are filled regions

    # ------------------------------------------------------------------ conditions
    def cond_ok(self, c, R, o):
        cls = self.f.tagname(c.get('ptr')); x = c.get('obj') or {}
        comp = x.get('m_comp'); neg = bool(x.get('m_negateDirCondition'))
        ctx = self.ctx
        if cls == 'GConditionInt':
            p = x.get('m_param'); v = x.get('m_value')
            if p == 3:                                   # detail level 1 coarse / 2 medium / 3 fine
                return (ctx.detail == v) if comp == 3 else (ctx.detail != v) if comp == 0 else True
            return True                                  # other int params (selection / highlight states): drawn
        if cls == 'GConditionSelected': return False         # drawn only while the element is selected (camera frusta, grips)
        if cls in ('GConditionDir', 'GConditionCut'):
            Rl = R.tolist() if hasattr(R, 'tolist') else R              # 3x3 on Python floats: this runs ~300k times per Structural render
            m = x['m_dir']; m0, m1, m2 = float(m[0]), float(m[1]), float(m[2])
            d0 = Rl[0][0] * m0 + Rl[0][1] * m1 + Rl[0][2] * m2; d1 = Rl[1][0] * m0 + Rl[1][1] * m1 + Rl[1][2] * m2; d2 = Rl[2][0] * m0 + Rl[2][1] * m1 + Rl[2][2] * m2
            n = (d0 * d0 + d1 * d1 + d2 * d2) ** 0.5
            if n: d0, d1, d2 = d0 / n, d1 / n, d2 / n
            cd = self._ctx_dir
            if cd is None or cd[0] is not ctx.dir: cd = self._ctx_dir = (ctx.dir, [float(t) for t in ctx.dir])
            dv = d0 * cd[1][0] + d1 * cd[1][1] + d2 * cd[1][2]
            d = np.array([d0, d1, d2]) if comp in (6, 7) else None
            if comp == 10:   r = dv > 1 - 1e-3                             # (?) view direction equals d
            elif comp == 0:
                # (?) view direction perpendicular to d; in 2D family content (drafting views: detail components, symbols) these are the
                # family's reference planes/lines, never shown in the project (2020 Residential 'at grade' vs Revit's export)
                r = abs(dv) < 1e-3
            elif comp == 8:  r = abs(dv) > 1 - 1e-3                        # (?) view direction parallel to d (either sign)
            elif comp in (6, 7):
                cut = self.is_cut(x, d, R, o) if cls == 'GConditionCut' else (ctx.cut_n is not None and _par(d, ctx.cut_n))
                r = cut if comp == 6 else not cut
            else:
                self.unknown_conds[(cls, comp)] = self.unknown_conds.get((cls, comp), 0) + 1; r = True
            return (not r) if neg else r
        self.unknown_conds[(cls, comp)] = self.unknown_conds.get((cls, comp), 0) + 1
        return True

    def is_cut(self, x, d, R, o):
        """GConditionCut: the view's cut plane (normal parallel to d) lies inside [rangeLo, rangeHi] measured along the
        condition direction from the node's local origin"""
        ctx = self.ctx
        if ctx.cut_n is None or not _par(d, ctx.cut_n): return False
        h = float(np.dot(ctx.cut_o - np.asarray(o, float), d))
        return x.get('m_rangeLo', -1e9) - 1e-9 <= h <= x.get('m_rangeHi', 1e9) + 1e-9

    # ------------------------------------------------------------------ walk
    def walk_record(self, eid, R=None, o=None, depth=0, out=None, inherited_gs=None, seen=None):
        out = out if out is not None else {'curves': [], 'solids': [], 'texts': [], 'fills': [], 'instances': []}
        rec = self.f.graphics(eid)
        if not rec or rec.get('class') != 'GElement':
            # no graphics of its own (detail components, annotation symbols): the symbol's graphics through the instance transform
            r = self.f.rec(eid, 'FamilyInstance') if depth == 0 else None
            ii = ob((r or {}).get('fields', {}).get('m_pInstanceInfo')) if r else None
            if ii and ii.get('m_Trf'):
                M = np.asarray(ii['m_Trf']['m_3x3'], float); oo = np.asarray(ii['m_Trf']['m_or'], float)
                if self.annotation_scale and self.is_annotation(eid): M = M * self.ctx.scale
                R0 = I3 if R is None else np.asarray(R, float); o0 = np.zeros(3) if o is None else np.asarray(o, float)
                return self.walk_record(self.f.eid(ii.get('m_symbolId')), R0 @ M, R0 @ oo + o0, depth + 1, out, inherited_gs, seen)
            return out
        R = I3 if R is None else np.asarray(R, float); o = np.zeros(3) if o is None else np.asarray(o, float)
        col = gfx.Collector(self.f); col.handles = {}; col._index(rec['fields'])
        self._col = col
        self.node({'obj': rec['fields'], 'ptr': None}, R, o, depth, out, inherited_gs, eid)
        return out

    def node(self, n, R, o, depth, out, gs, eid):
        n = self._col.deref(n)
        if not isinstance(n, dict): return
        x = n.get('obj')
        if not isinstance(x, dict): return
        cls = self.f.tagname(n.get('ptr')) if n.get('ptr') is not None else 'GElement'
        gi = x.get('m_GInfo') or {}
        g = gi.get('m_categoryId'); g = self.f.eid(g) if g is not None else -1
        if g == -1: g = gs
        conds = x.get('m_oConditions') or []
        if cls == 'GGroup' and not getattr(self, '_in_frame', False) and self._face_frame_group(x):
            # per-view-direction face outline (GGroup of four GFilter(dir comp 10) -> GLine): its curves are marked 'frame' so callers can
            # tell them from symbolic lines (Snowdon Site A101: Revit draws none for the 'Union Station' site family; rst framing keeps them)
            self._in_frame = True
            try:
                k0 = len(out['curves']); self.node(n, R, o, depth, out, gs, eid)
                for c_ in out['curves'][k0:]: c_['frame'] = True
            finally: self._in_frame = False
            return
        if conds and not self.is_2d(eid) and self._ref_plane(x, conds):
            # 3D families too: GFilter(dir comp 0) over one 4-direction face-frame GGroup is a family reference plane, never printed
            # (2022 rst_advanced pile caps 140767: centre / face planes drawn across the caps in plan and down the piles in sections,
            # S-1.0 'Typical Column Detail' P .665; RVT_REFPLANE3D=0 restores them)
            self.ref_planes_skipped = getattr(self, 'ref_planes_skipped', 0) + 1
            return
        if conds and self.is_2d(eid) and any(self.f.tagname(c.get('ptr')) == 'GConditionDir' and (c.get('obj') or {}).get('m_comp') == 0 for c in conds):
            # 2D families: GFilter(dir comp 0) -> GGroup -> 4 x GFilter(comp 10) -> GLine is a reference plane / line, never drawn in a project
            # (2020 Residential section head, break lines, lumber; the visible outlines are filled-region boundaries)
            return
        if conds:
            # conditions of the same kind are alternatives (OR), different kinds must all hold (AND)  (?)
            groups = {}
            for c in conds:
                k = (c.get('ptr'), (c.get('obj') or {}).get('m_comp'), (c.get('obj') or {}).get('m_param'))
                groups.setdefault(k, []).append(c)
            if not all(any(self.cond_ok(c, R, o) for c in g) for g in groups.values()): return
            if any(self.f.tagname(c.get('ptr')) == 'GConditionCut' and (c.get('obj') or {}).get('m_comp') == 6 and not (c.get('obj') or {}).get('m_negateDirCondition') for c in conds):
                self._cutdepth = getattr(self, '_cutdepth', 0) + 1
                try: self._node_body(n, x, cls, gi, g, R, o, depth, out, eid)
                finally: self._cutdepth -= 1
                return
        self._node_body(n, x, cls, gi, g, R, o, depth, out, eid)

    def _node_body(self, n, x, cls, gi, g, R, o, depth, out, eid):
        # Hidden family graphics remain in the saved symbol, including both the
        # surface and the boundary of an optional masking region. The same
        # 0xe0 visibility bits occur on optional detail curves.
        if ((gi.get('m_flags') or 0) & 0xe0 == 0xe0 and depth > 0
                and cls in ('Geometry', 'GLine', 'GArc', 'GEllipse', 'GPolyLine')
                and self.is_2d(eid) and os.environ.get('RVT_DETAIL_VISIBILITY', '1') == '1'):
            return
        if cls in ('GElement', 'GFilter', 'GGroup', 'GNode') or (x.get('m_subNodes') is not None and cls not in ('Geometry',)):
            for s in x.get('m_subNodes') or []: self.node(s, R, o, depth, out, g, eid)
            return
        T = lambda pts: (np.asarray(pts, float) @ R.T + o).tolist()
        if cls == 'Geometry':
            faces = [ob(fc) or {} for fc in x.get('m_pFaces') or []]
            if faces and all(fo.get('m_pGFilling') is not None for fo in faces) and (self.is_2d(eid) or self._flat_regions(x, faces, R)):
                # filled region inside a family / detail component: planar faces carrying a fill (pattern, colour, placer)
                self._fills_from_faces(x, faces, R, o, g, eid, out)
                return
            if x.get('m_pFaces'): out['solids'].append({'geo': x, 'R': R, 'o': o, 'gs': g, 'elem': eid, 'flags': gi.get('m_flags'), 'cutnode': getattr(self, '_cutdepth', 0) > 0})
            return
        if cls == 'GInstance':
            ii = ob(x.get('m_instanceInfo')) or {}
            t = ii.get('m_Trf') or {}
            sid = self.f.eid(ii.get('m_symbolId'))
            if depth >= self.max_depth or not t: return
            M = np.asarray(t['m_3x3'], float); oo = np.asarray(t['m_or'], float)
            out['instances'].append(sid)
            if self.f.rec(sid, 'FamilyInstance'): return               # nested hosted instances are separate elements
            self.walk_record(sid, R @ M, R @ oo + o, depth + 1, out, g)
            if depth == 0: self._pretagging(sid, R @ M, R @ oo + o, out, eid)
            self._col = self._colstack_restore(eid)
            return
        if cls == 'GArray':
            # repeating details (2020 Commercial parapet bricks): m_numInstances copies of the symbol, copy k placed at m_instanceInfo's
            # transform composed with m_stepTrf applied k times (step in the symbol's own coordinates)
            ii = ob(x.get('m_instanceInfo')) or {}
            t = ii.get('m_Trf') or {}; st = x.get('m_stepTrf') or {}
            sid = self.f.eid(ii.get('m_symbolId'))
            if depth >= self.max_depth or not t or sid in (None, -1): return
            M = np.asarray(t['m_3x3'], float); oo = np.asarray(t['m_or'], float)
            S = np.asarray(st.get('m_3x3') or np.eye(3), float); so = np.asarray(st.get('m_or') or [0, 0, 0], float)
            Mk = np.eye(3); ok = np.zeros(3)
            for k in range(min(int(x.get('m_numInstances') or 0), 2000)):
                out['instances'].append(sid)
                self.walk_record(sid, R @ M @ Mk, R @ (oo + M @ ok) + o, depth + 1, out, g)
                ok = ok + Mk @ so; Mk = Mk @ S
            self._col = self._colstack_restore(eid)
            return
        # 2D / curve leaves: reuse the generic collector on this single node
        sub = gfx.Collector(self.f); sub.handles = self._col.handles
        sub.node(n, [], g)
        for p in sub.prims:
            p['elem'] = eid
            if p.get('pts'): p['pts'] = T(p['pts'])
            if p.get('loops'): p['loops'] = [T(l) for l in p['loops'] if l]
            if p['t'] == 'text' and p.get('origin') is not None:
                p['origin'] = T([p['origin']])[0]
                if p.get('x') is not None: p['x'] = (R @ np.asarray(p['x'], float)).tolist()
                if p.get('y') is not None: p['y'] = (R @ np.asarray(p['y'], float)).tolist()
            {'line': out['curves'], 'fill': out['fills'], 'text': out['texts']}.get(p['t'], out['curves']).append(p)

    def _flat_regions(self, geo, faces, R):
        """plan/ceiling/3D-plan symbols: every face of the node carries a fill and lies in a plane parallel to the view plane -> a 2D region
        (masking regions of column and fixture families), not a model solid"""
        if self.ctx.kind not in ('plan',): return False
        try:
            import rvt_brep
            for fc in geo.get('m_pFaces') or []:
                pl = rvt_brep.plane_of((ob(fc) or {}).get('m_pSurf'))
                if not pl: return False
                n = np.cross(np.asarray(pl[1], float), np.asarray(pl[2], float)); n = np.asarray(R, float) @ n
                n = n / (np.linalg.norm(n) or 1)
                if abs(float(n @ np.asarray(self.ctx.dir, float))) < 0.999: return False
            return True
        except Exception: return False

    @staticmethod
    def _chain_loops(polys, tol=1e-6):
        """closed loops from edge polylines (3D point lists) by joining matching end points"""
        rest = [list(map(np.asarray, p)) for p in polys if len(p) > 1]; loops = []
        while rest:
            cur = rest.pop(0)
            grew = True
            while grew and rest:
                grew = False
                for i, q in enumerate(rest):
                    if np.linalg.norm(cur[-1] - q[0]) < tol: cur = cur + q[1:]
                    elif np.linalg.norm(cur[-1] - q[-1]) < tol: cur = cur + q[::-1][1:]
                    elif np.linalg.norm(cur[0] - q[-1]) < tol: cur = q[:-1] + cur
                    elif np.linalg.norm(cur[0] - q[0]) < tol: cur = q[::-1][:-1] + cur
                    else: continue
                    rest.pop(i); grew = True; break
            if len(cur) > 2:
                if np.linalg.norm(cur[0] - cur[-1]) > tol: cur = cur + [cur[0]]
                loops.append([c.tolist() for c in cur])
        return loops

    def _fills_from_faces(self, geo, faces, R, o, g, eid, out):
        try:
            import rvt_brep
            loops_by_h = {fr['handle']: fr['loops'] for fr in rvt_brep.planar_faces(geo)}
        except Exception: return
        # boundary edges: each edge has its own line style (GInfo category = graphics style) and m_flags bit 0 = visible (masking regions and
        # invisible boundaries: 6, drawn boundaries: 7 - 2020 Residential detail components vs Revit's DXF); edge = chord between its end points
        # in the face's (u, v) (interior points not used yet)
        planes = {}; edge_polys = {}; edge_gs = {}
        for fc in geo.get('m_pFaces') or []:
            fo = ob(fc) or {}
            pl = rvt_brep.plane_of(fo.get('m_pSurf')) if fo.get('m_pSurf') else None
            if pl: planes[fc.get('handle')] = pl
        all_polys = {}; curved_ = set(); arcs_ = os.environ.get('RVT_EDGE_ARCS', '1') == '1'
        for ed in geo.get('m_pEdges') or []:                  # every boundary edge (also invisible ones: masking regions) for loops the reader cannot build (curved edges)
            eo = ob(ed) if isinstance(ed, dict) else None
            if not isinstance(eo, dict): continue
            refs = [r.get('ref') if isinstance(r, dict) else None for r in eo.get('m_pFace') or []]
            side = next((i for i, r in enumerate(refs) if r in planes), None); fl_ = eo.get('m_firstAndLastEdgePnts') or []
            if side is None or len(fl_) < 2: continue
            try:
                uvs = [ob(fl_[0])['uv'][side]] + [ob(q)['uv'][side] for q in eo.get('m_interiorEdgePnts') or []] + [ob(fl_[1])['uv'][side]]
                if len(uvs) > 2: curved_.add(refs[side])
                uvs = (arcs_ and edge_arc_uv(uvs)) or uvs
                all_polys.setdefault(refs[side], []).append([rvt_brep.uv3d(planes[refs[side]], *uv) for uv in uvs])
            except Exception: pass
        for ed in geo.get('m_pEdges') or []:
            eo = ob(ed) if isinstance(ed, dict) else None
            if not isinstance(eo, dict): continue
            # 2D families (detail items, annotations): bit 0 does not decide, every boundary edge with a visible line style is drawn
            # (2020 Commercial parapet: C channels, deck, brick with flags 6/14 drawn by Revit; masking boundaries use <Invisible lines>)
            if not (eo.get('m_flags') or 0) & 1 and not self.is_2d(eid): continue
            gsid = self.f.eid((eo.get('m_GInfo') or {}).get('m_categoryId'))
            if gsid in (None, -1) or gsid in self.invisible_gs: continue
            refs = [r.get('ref') if isinstance(r, dict) else None for r in eo.get('m_pFace') or []]
            side = next((i for i, r in enumerate(refs) if r in planes), None)
            fl_ = eo.get('m_firstAndLastEdgePnts') or []
            if side is None or len(fl_) < 2: continue
            pl = planes[refs[side]]
            try:
                uvs = [ob(fl_[0])['uv'][side]] + [ob(q)['uv'][side] for q in eo.get('m_interiorEdgePnts') or []] + [ob(fl_[1])['uv'][side]]     # curved edges: interior points
                uvs = (arcs_ and edge_arc_uv(uvs)) or uvs
                P3 = [rvt_brep.uv3d(pl, *uv) for uv in uvs]
            except Exception: continue
            out['curves'].append({'t': 'line', 'pts': (np.asarray(P3, float) @ R.T + o).tolist(), 'gs': gsid, 'elem': eid, 'cond': [], 'boundary': True})
            edge_polys.setdefault(refs[side], []).append(P3)
            edge_gs.setdefault(refs[side], gsid)
        hs = [fc.get('handle') for fc in geo.get('m_pFaces') or []]
        for h, fo in zip(hs, faces):
            gf = ob(fo.get('m_pGFilling')) or {}
            loops = loops_by_h.get(h)
            if loops and all_polys.get(h) and os.environ.get('RVT_FACE_EDGELOOPS', '1') == '1':
                ch_ = [l for l in self._chain_loops(all_polys[h]) if np.linalg.norm(np.asarray(l[0]) - np.asarray(l[-1])) < 1e-6]
                if len(ch_) > len(loops): loops = ch_; self.__dict__.setdefault('_edgeloop_fix', 0); self._edgeloop_fix += 1      # a face whose curved-edge loop the reader dropped (masking region with the building outline as a hole)
                elif arcs_ and h in curved_ and len(ch_) == len(loops): loops = ch_      # the reader's loops join a curved edge's end points with one chord: a bent bar's fill gets chamfered corners, a break line's mask a straight top that hides what Revit shows above the wave (2026 Snowdon Structural S600 'Drilled Pier'); RVT_EDGE_ARCS=0: chords (old)
            if not loops and edge_polys.get(h):
                loops = self._chain_loops(edge_polys[h])         # loops the reader could not build (curved edges): chained from the edge polylines
            if not loops: continue
            T = [(np.asarray(l, float) @ R.T + o).tolist() for l in loops if len(l) > 2]
            pl = gf.get('m_placer') or {}
            out['fills'].append({'t': 'fill', 'loops': T, 'edge_gs': self.f.eid((fo.get('m_GInfo') or {}).get('m_categoryId')), 'pattern': self.f.eid(gf.get('m_patternId')), 'color': gf.get('m_fillColor'),
                                 'placer': pl, 'R': R.tolist(), 'gs': g, 'elem': eid, 'fill_flags': gf.get('m_flags')})

    def _ref_plane(self, x, conds):
        """one GConditionDir of comparison 0 (view direction perpendicular to the plane normal) over exactly one face-frame GGroup"""
        if os.environ.get('RVT_REFPLANE3D', '1') != '1' or len(conds) != 1: return False
        c = conds[0]
        if self.f.tagname(c.get('ptr')) != 'GConditionDir' or (c.get('obj') or {}).get('m_comp') != 0 or (c.get('obj') or {}).get('m_negateDirCondition'): return False
        subs = [self._col.deref(q) for q in x.get('m_subNodes') or []]
        if len(subs) != 1 or not isinstance(subs[0], dict) or self.f.tagname(subs[0].get('ptr')) != 'GGroup': return False
        return self._face_frame_group(subs[0].get('obj') or {})

    def _face_frame_group(self, x):
        """GGroup whose children are all GFilter nodes with one direction condition of comparison 10 over a single GLine"""
        subs = x.get('m_subNodes') or []
        if len(subs) < 2: return False
        for s_ in subs:
            n_ = self._col.deref(s_)
            if not isinstance(n_, dict) or self.f.tagname(n_.get('ptr')) != 'GFilter': return False
            o_ = n_.get('obj') or {}; cs_ = o_.get('m_oConditions') or []
            if len(cs_) != 1 or self.f.tagname(cs_[0].get('ptr')) != 'GConditionDir' or (cs_[0].get('obj') or {}).get('m_comp') != 10: return False
            leaves = [self._col.deref(q) for q in o_.get('m_subNodes') or []]
            if len(leaves) != 1 or not isinstance(leaves[0], dict) or self.f.tagname(leaves[0].get('ptr')) != 'GLine': return False
        return True

    def _pretagging(self, sid, R, o, out, eid):
        """plan symbol of a model family: the nested generic annotation stored on the FamilySymbol as m_pretaggingGNodes (paper feet, scaled by
        the view scale, rotating with the instance). Revit 2024 PDF Snowdon E010 plans: the device triangles. Its lines are drawn, its
        label text ('?') and the nested family's reference lines are not. RVT_PRETAG=0 switches it off."""
        if self.ctx.kind != 'plan' or os.environ.get('RVT_PRETAG', '1') != '1' or not self.ctx.scale: return
        r = self.f.rec(sid, 'FamilySymbol')
        nodes = ((r or {}).get('fields') or {}).get('m_pretaggingGNodes') if r else None
        if not nodes: return
        col = gfx.Collector(self.f); col.handles = {}; col._index(nodes)
        old_col, old_2d = self._col, self.is_2d
        self._col = col; self.is_2d = lambda e: True
        tmp = {'curves': [], 'solids': [], 'texts': [], 'fills': [], 'instances': []}
        # Revit 2023+ keeps the mirrored frame of a face hosted symbol and turns its texts readable about their box centre; Revit 2022 un-mirrors
        # the frame (2023 rme_basic E201 / E301: all 28 'OS' centres at the mirrored position, 9.03 pt from the 2022 ones = twice the box centre
        # offset 4.51 pt; same stored data in both files). RVT_PRETAG_MIRROR_YEAR (default 2023, 0 off)
        my = int(os.environ.get('RVT_PRETAG_MIRROR_YEAR', '2023'))
        if my and not hasattr(self, '_file_year_'):
            from .gcsched import file_year
            self._file_year_ = file_year(getattr(self.f, 'fn', None) or '')
        keep = bool(my) and (getattr(self, '_file_year_', None) or 0) >= my
        Ra = annotation_frame(R, self.ctx.dir, nomirror=not keep) if os.environ.get('RVT_PRETAG_FLAT', '1') == '1' else np.asarray(R, float)
        try:
            for n in nodes: self.node(n, Ra * float(self.ctx.scale), o, 1, tmp, None, eid)
        finally: self._col, self.is_2d = old_col, old_2d
        for p in tmp['curves']: p['pretag'] = True; out['curves'].append(p)
        if os.environ.get('RVT_PRETAG_TEXT', '1') == '1':
            # plain texts of the nested annotation print (2022 rme_basic E201 lighting plan: 'OS' beside the wall-hosted occupancy sensors, 21 in the Revit PDF);
            # an unresolved label keeps its '?' placeholder, which Revit does not print (Snowdon E010)
            for p in tmp['texts']:
                if os.environ.get('RVT_PRETAG_DBG'): print('PRETAGTEXT', eid, repr(p.get('text')), p.get('flags'), p.get('tag'), flush=True)
                if (p.get('text') or '').strip() in ('', '?'): continue
                if keep: p = readable_text(p, self.ctx.dir)
                p['pretag'] = True; out['texts'].append(p)

    def _colstack_restore(self, eid):
        rec = self.f.graphics(eid)
        col = gfx.Collector(self.f); col.handles = {}
        if rec: col._index(rec['fields'])
        return col
