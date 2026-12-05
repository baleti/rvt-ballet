"""solver.spatial (lane geometry/spatial, c5x-opussolvergeom): room / space membership as Revit derives it.

Rule G1 (status: CANDIDATE until the evidence in PATTERNS '## OPUS-SOLVER geom 1' says PROVEN):
  Revit keeps, per level and phase, a stored plan arrangement LevelRoomPlan.m_planTopology: 2D segments of every room-bounding
  element (m_segments: points + key (element id, sub index)), closed circuits (m_circuits: sides, area, envelope) and the rooms placed
  on that level (m_rooms). A RoomElem stores only its seed point (m_point); its region is the cell of the arrangement that holds the seed.
  A FamilyInstance stores the room it stands in (FamInstDesignPropertyManager.m_idRoom; m_idSpace for MEP spaces).
  Prediction: m_idRoom(FI) = the room whose seed lies in the same cell as the FI location point, else no room.
Nothing here writes; callers get a value or a Refusal with the exact reason (never a guess).
"""
import os, sys
for _lib in ('~/rvt-research', '~/rvt-research/write-lab'):
    _p = os.path.expanduser(_lib)
    if _p not in sys.path: sys.path.insert(0, _p)

GAP_MAX_FT = 1.0
UNKNOWN_BAND_FT = 3.0      # boundary band for a bounding element whose thickness is not decoded (roof edge, column, floor...): conservative
NOID = (4294967295, 0xFFFFFFFFFFFFFFFF, -1)


class Refusal(Exception):
    """the rule cannot decide; .reason says exactly what is not understood"""


def _eid(v):
    """EID(...) object / int / dict -> int or None"""
    if v is None: return None
    for a in ('id', 'value', 'v'):
        if hasattr(v, a): v = getattr(v, a); break
    if isinstance(v, dict): v = v.get('m_id', v.get('m_linkInstOrHostId'))
    try: v = int(v)
    except Exception:
        s = str(v)
        if s.startswith('EID('): v = int(s[4:-1])
        else: return None
    return None if v in NOID else v


def _obj(o):
    return o['obj'] if isinstance(o, dict) and 'obj' in o else o


class Plan:
    """one LevelRoomPlan: level, rooms, segments, cells (shapely polygons)"""
    def __init__(self, eid, f):
        t = _obj(f.get('m_planTopology')) or {}
        self.eid = eid; self.plan_id = _eid(f.get('m_planId'))
        self.level = _eid(t.get('m_levelId')); self.rooms = [_eid(r) for r in t.get('m_rooms') or []]
        self.elev_offset = t.get('m_elevOffset'); self.bot = t.get('m_botOffset'); self.top = t.get('m_topOffset'); self.which = t.get('m_whichElev')
        self.segments = []
        for s in t.get('m_segments') or []:
            pts = (s.get('m_info') or {}).get('m_points') or []
            key = s.get('m_key') or {}
            self.segments.append(([tuple(map(float, p[:2])) for p in pts], _eid((key.get('m_item') or {}).get('m_linkInstOrHostId')), key.get('m_subIndex'), int(key.get('m_majorIndex') or 0)))
        self.seg = {(e, mj, si): p for p, e, si, mj in self.segments}
        self.circuits = [(c.get('m_area'), c.get('m_envelope'), c.get('m_sides'), _eid(c.get('m_id'))) for c in t.get('m_circuits') or []]
        self._cells = None; self.max_gap = 0.0

    def circuit_loop(self, sides):
        """circuit sides -> closed point loop. A side names a segment by (element, major index, sub index); a negative sub index -k-1 is
        segment k traversed backwards. Sides are not always listed in chain order (2020 Residential plan 160842): they are chained greedily
        by nearest endpoint, each gap closed by a straight join and recorded (self.max_gap); a gap above GAP_MAX_FT refuses."""
        pieces = []
        for s in sides:
            e = _eid((s.get('m_item') or {}).get('m_linkInstOrHostId')); si = int(s.get('m_subIndex')); mj = int(s.get('m_majorIndex') or 0)
            if si >= 1 << 31: si -= 1 << 32
            p = self.seg.get((e, mj, si if si >= 0 else -si - 1))
            if p is None: raise Refusal('plan %d: circuit side (%s, %d, %d) names no stored segment' % (self.eid, e, mj, si))
            pieces.append(list(p) if si >= 0 else list(p)[::-1])
        d = lambda u, v: max(abs(u[0] - v[0]), abs(u[1] - v[1]))
        pts = list(pieces.pop(0))
        while pieces:
            k = min(range(len(pieces)), key=lambda i: d(pts[-1], pieces[i][0]))
            p = pieces.pop(k); g = d(pts[-1], p[0]); self.max_gap = max(self.max_gap, g)
            if g > GAP_MAX_FT: raise Refusal('plan %d: circuit sides do not chain at %r / %r' % (self.eid, pts[-1], p[0]))
            pts.extend(p[1:] if g <= 1e-9 else p)
        g = d(pts[-1], pts[0]); self.max_gap = max(self.max_gap, g)
        if g > GAP_MAX_FT: raise Refusal('plan %d: circuit does not close (gap %.3f ft)' % (self.eid, g))
        return pts

    def cells(self):
        """per stored circuit: shapely polygon of its location-line loop, or None with the reason in self.bad[i] when the loop is not
        understood (a point inside that circuit's stored envelope then refuses)"""
        if self._cells is None:
            from shapely.geometry import Polygon
            out = []; self.bad = {}
            for i, (area, env, sides, cid) in enumerate(self.circuits):
                try: out.append(Polygon(self.circuit_loop(sides)).buffer(0))      # location-line loop; stored m_area is the finish-face area (smaller), formula open (queue 8)
                except Refusal as x: out.append(None); self.bad[i] = str(x)
            self._cells = out
        return self._cells

    def envelope_has(self, i, xy, pad=0.0):
        c = ((self.circuits[i][1] or {}).get('m_corners')) or []
        if len(c) != 2: return True
        (x0, y0), (x1, y1) = c[0][:2], c[1][:2]
        return min(x0, x1) - pad <= xy[0] <= max(x0, x1) + pad and min(y0, y1) - pad <= xy[1] <= max(y0, y1) + pad

    def cell_of(self, xy, tol=1e-6):
        """index of the smallest understood cell strictly containing xy (None: in no cell); Refusal when xy is within tol of that
        cell's boundary or inside the envelope of a circuit whose loop is not understood"""
        from shapely.geometry import Point
        P = Point(xy); C = self.cells()
        for i in self.bad:
            if (self.circuits[i][0] or 0) <= 1e-9: continue      # exterior outline (negative) or degenerate tree (0): never holds a room region
            if self.envelope_has(i, xy, tol): raise Refusal('point %r is inside circuit %s whose loop is not understood: %s' % (xy, self.circuits[i][3], self.bad[i]))
        hit = sorted((i for i, c in enumerate(C) if c is not None and c.contains(P)), key=lambda i: C[i].area)
        for i, c in enumerate(C):
            if c is not None and c.boundary.distance(P) <= tol: raise Refusal('point %r lies on the boundary of circuit %s' % (xy, self.circuits[i][3]))
        return hit[0] if hit else None


    def seed_in(self, xy, c, tol=1e-6):
        """True when room seed xy lies in understood cell c (the FI's cell); a seed inside a not-understood positive circuit is outside c
        unless that circuit's envelope meets c, which refuses (the cells of one plan are disjoint faces of the arrangement)"""
        from shapely.geometry import Point, box
        C = self.cells(); P = Point(xy)
        for i in self.bad:
            if (self.circuits[i][0] or 0) <= 1e-9 or not self.envelope_has(i, xy, tol): continue
            (x0, y0), (x1, y1) = [q[:2] for q in self.circuits[i][1]['m_corners']]
            if C[c].intersects(box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))) and not C[c].touches(box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))):
                raise Refusal('room seed %r is inside circuit %s whose loop is not understood and which may overlap cell %s' % (xy, self.circuits[i][3], self.circuits[c][3]))
            return False
        hit = sorted((i for i, q in enumerate(C) if q is not None and q.contains(P)), key=lambda i: C[i].area)
        return bool(hit) and hit[0] == c


class Spatial:
    """room/space membership model of one file, from the decoded records (rvt_xcache)"""
    def __init__(self, path, recs=None):
        eh = {}
        if recs is None:
            import rvt_xcache
            X = rvt_xcache.get_x(path); recs = X['recs']; eh = X.get('eh') or {}
        self.cat = {}
        for k, h in eh.items():      # element header: BuiltInCategory as 2**32 + negative id (OST_Furniture -2000080, OST_Doors -2000023)
            c = _eid((h or {}).get('m_categroryId'))
            if c is not None: self.cat[int(k[0] if isinstance(k, tuple) else k)] = c - (1 << 32) if c >= 1 << 31 else c
        self.path = path
        self.cls = {}; self.f = {}
        for k, r in recs.items():
            i = int(k[0]); self.cls[i] = str(k[1]); self.f[i] = r.get('fields') or {}
        self.plans_all = [Plan(i, self.f[i]) for i, c in self.cls.items() if c == 'LevelRoomPlan' and _obj(self.f[i].get('m_planTopology'))]
        # only phase topologies (AllPlanTopologies, m_phaseId) hold rooms/spaces; AreaSchemePlanTopologies hold Areas (RoomElem with an area
        # scheme, never an m_idRoom: 2020 Residential area 180223). FamilyInstance.Room is the room in the LAST project phase (API doc; checked
        # against every stored m_idRoom of the corpus, PATTERNS geom 1)
        ph = [i for i, c in self.cls.items() if c == 'AllProjectPhases']
        self.phases = [_eid(x) for x in (self.f[ph[0]].get('m_phaseIds') or [])] if len(ph) == 1 else []
        for p in self.plans_all: p.phase = _eid((self.f.get(p.plan_id) or {}).get('m_phaseId')) if self.cls.get(p.plan_id) == 'AllPlanTopologies' else None
        tp = sorted({p.phase for p in self.plans_all if p.phase is not None})
        # last project phase; without a decoded AllProjectPhases (2017 rac_advanced) only a file whose phase topologies all share ONE phase is decidable
        self.last_phase = self.phases[-1] if self.phases else (tp[0] if len(tp) == 1 else None)
        self.room_levels = {_eid(self.f[r].get('m_levelId')) for r, c in self.cls.items() if c == 'RoomElem' and _eid(self.f[r].get('m_areaSchemeId')) is None}
        self.plans = [p for p in self.plans_all if p.phase is not None and p.phase == self.last_phase]

    def room_seed(self, rid):
        f = self.f.get(rid) or {}
        p = f.get('m_point')
        return tuple(map(float, p[:2])) if p and len(p) >= 2 else None

    def fi_point(self, eid):
        f = self.f[eid]
        ii = _obj(f.get('m_pInstanceInfo')) or {}
        o = (ii.get('m_Trf') or {}).get('m_or')
        if o is None: raise Refusal('element %d has no instance transform origin' % eid)
        return tuple(map(float, o[:3]))

    def stored_membership(self, eid):
        dm = _obj(self.f[eid].get('m_pDesignPropManager')) or {}
        return _eid(dm.get('m_idRoom')), _eid(dm.get('m_idSpace'))

    def type_width(self, eid):
        """full width (ft) of a wall's type (sum of compound layer widths) or None"""
        t = _eid(self.f.get(eid, {}).get('m_WallAttributesId'))
        cs = _obj((self.f.get(t) or {}).get('m_pCompoundStructure')) if t else None
        if not cs: return None
        try: return sum(float(l['m_layerWidth']) for l in cs.get('m_layers') or [])
        except Exception: return None

    def band(self, eid):
        """distance from a plan segment of element eid within which a point may lie inside the element's thickness: the plan loops run
        on location lines while Revit bounds rooms at finish faces, so the FULL type width is used (any location line choice is covered)"""
        c = self.cls.get(eid)
        if c == 'CurveElem': return 0.0      # room separation line: no thickness
        if c == 'SWall':
            w = self.type_width(eid)
            return w if w is not None else UNKNOWN_BAND_FT
        return UNKNOWN_BAND_FT

    def band_check(self, lvl, pt):
        from shapely.geometry import Point, LineString
        P = Point(pt[:2])
        for pl in self.plans_for_level(lvl):
            for p, e, si, mj in pl.segments:
                if len(p) < 2: continue
                b = self.band(e)
                if LineString(p).distance(P) <= b + 1e-6: raise Refusal('point %r is within %.3f ft of bounding element %s (%s): inside its thickness band, room boundary there is at a face the plan does not store' % (pt[:2], b, e, self.cls.get(e)))

    def plans_for_level(self, level):
        return [p for p in self.plans if p.level == level]

    def predict_membership(self, eid, point=None):
        """predicted (m_idRoom, m_idSpace) for FamilyInstance eid at point (default: its stored origin). Rooms and MEP spaces are both
        seeds listed in LevelRoomPlan.m_rooms; class RoomElem -> m_idRoom, any other seed class -> m_idSpace. Refusal when undecidable."""
        if self.cls.get(eid) != 'FamilyInstance': raise Refusal('element %d is %s, not a FamilyInstance' % (eid, self.cls.get(eid)))
        f = self.f[eid]; lvl = _eid(f.get('m_assocLevelId'))
        pt = point or self.fi_point(eid)
        rooms, spaces = set(), set()
        if self.last_phase is None and self.room_levels: raise Refusal('file has rooms/spaces but its last phase is not decoded')
        if lvl in self.room_levels and not self.plans_for_level(lvl): raise Refusal('level %s has rooms/spaces but no decoded last-phase plan topology' % lvl)
        if lvl is None and self.room_levels: raise Refusal('element %d has no level' % eid)
        self.band_check(lvl, pt)
        for pl in self.plans_for_level(lvl):
            c = pl.cell_of(pt[:2])
            if c is None: continue
            for r in pl.rooms:
                sd = self.room_seed(r) if r is not None else None
                if sd is None: continue
                if _eid((self.f.get(r) or {}).get('m_areaSchemeId')) is not None: raise Refusal('area %d listed in a phase topology (not witnessed)' % r)
                if pl.seed_in(sd, c): (rooms if self.cls.get(r) == 'RoomElem' else spaces).add(r)
        for nm, s in (('rooms', rooms), ('spaces', spaces)):
            if len(s) > 1: raise Refusal('element %d: point %r is in cells holding several %s %s (redundant, or several phases)' % (eid, pt, nm, sorted(s)))
        return (min(rooms) if rooms else None), (min(spaces) if spaces else None)

    def predict_room(self, eid, point=None):
        return self.predict_membership(eid, point)[0]
