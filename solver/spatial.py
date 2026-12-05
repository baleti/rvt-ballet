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
ZTOL = 1e-6
CAT_ROOMS, CAT_SPACES = -2000160, -2003600      # BuiltInCategory OST_Rooms, OST_MEPSpaces
UNKNOWN_BAND_FT = 3.0      # boundary band for a bounding element whose thickness is not decoded (roof edge, column, floor...): conservative
ABOVE_TOP_BAND_FT = 1.0      # refuse points this close above a room top inside its cell (observed IN up to +0.339 ft, rme_basic 2018)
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


def _lref(item):
    """id of the element inside a linked model named by a plan-topology item (m_linkRef.m_id / m_id64), None for host elements"""
    lr = (item or {}).get('m_linkRef') or {}
    v = lr.get('m_id64', lr.get('m_id'))
    try: v = int(v)
    except Exception: return None
    return None if v in NOID else v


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
            it = key.get('m_item') or {}
            self.segments.append(([tuple(map(float, p[:2])) for p in pts], _eid(it.get('m_linkInstOrHostId')), key.get('m_subIndex'), int(key.get('m_majorIndex') or 0), _lref(it)))
        # key = (host element or link instance, element inside the link (m_linkRef: 2024 Snowdon MEP files are bounded by a linked model), major, sub)
        self.seg = {(e, lr, mj, si): p for p, e, si, mj, lr in self.segments}
        self.circuits = [(c.get('m_area'), c.get('m_envelope'), c.get('m_sides'), _eid(c.get('m_id'))) for c in t.get('m_circuits') or []]
        self._cells = None; self.max_gap = 0.0

    def circuit_loop(self, sides):
        """circuit sides -> closed point loop. A side names a segment by (element, major index, sub index); a negative sub index -k-1 is
        segment k traversed backwards. Sides are not always listed in chain order (2020 Residential plan 160842): they are chained greedily
        by nearest endpoint, each gap closed by a straight join and recorded (self.max_gap); a gap above GAP_MAX_FT refuses."""
        pieces = []
        for s in sides:
            it = s.get('m_item') or {}; e = _eid(it.get('m_linkInstOrHostId')); si = int(s.get('m_subIndex')); mj = int(s.get('m_majorIndex') or 0)
            if si >= 1 << 31: si -= 1 << 32
            p = self.seg.get((e, _lref(it), mj, si if si >= 0 else -si - 1))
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
    def __init__(self, path, recs=None, X=None):
        eh = {}
        if X is not None: recs = X['recs']; eh = X.get('eh') or {}
        if recs is None:
            import rvt_xcache
            X = rvt_xcache.get_x(path); recs = X['recs']; eh = X.get('eh') or {}
        self.cat = {}
        for k, h in eh.items():      # element header: BuiltInCategory as 2**32 + negative id (OST_Furniture -2000080, OST_Doors -2000023)
            c = _eid((h or {}).get('m_categroryId'))
            if c is not None: self.cat[int(k[0] if isinstance(k, tuple) else k)] = c - (1 << 64) if c >= 1 << 63 else (c - (1 << 32) if c >= 1 << 31 else c)      # 4-byte ids (<=2023) / 8-byte ids (2024+)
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

    def band_check_plan(self, pl, pt):
        from shapely.geometry import Point, LineString
        P = Point(pt[:2])
        if True:
            for p, e, si, mj, lr in pl.segments:
                if len(p) < 2: continue
                b = self.band(e)
                if LineString(p).distance(P) <= b + 1e-6: raise Refusal('point %r is within %.3f ft of bounding element %s (%s): inside its thickness band, room boundary there is at a face the plan does not store' % (pt[:2], b, e, self.cls.get(e)))

    def plans_for_level(self, level):
        return [p for p in self.plans if p.level == level]

    def level_elev(self, lvl):
        """Level elevation (ft) = z of its datum plane (m_pFace.m_pSurf.m_origin), plane must be horizontal; None when not decodable"""
        f = self.f.get(lvl) or {}
        sf = _obj((_obj(f.get('m_pFace')) or {}).get('m_pSurf')) or {}
        o, x, y = sf.get('m_origin'), sf.get('m_xVec'), sf.get('m_yVec')
        if not o or not x or not y or abs(x[2]) > 1e-9 or abs(y[2]) > 1e-9: return None
        return float(o[2])

    def zrange(self, r):
        """vertical extent [lo, hi] of room/space r: level elevation + m_lowerOffset .. (upper limit level or own level) + m_upperOffset"""
        f = self.f.get(r) or {}; L = _eid(f.get('m_levelId')); U = _eid(f.get('m_upperLevelId')) or L
        e0, e1 = self.level_elev(L), self.level_elev(U)
        lo, hi = f.get('m_lowerOffset'), f.get('m_upperOffset')
        if None in (e0, e1, lo, hi): raise Refusal('room/space %d: vertical extent not decodable (levels %s/%s)' % (r, L, U))
        return e0 + float(lo), e1 + float(hi)

    def kind(self, r):
        c = self.cat.get(r)
        if c == CAT_ROOMS: return 0
        if c == CAT_SPACES: return 1
        raise Refusal('seed %d has category %s, neither Rooms nor MEP Spaces' % (r, c))

    def predict_membership(self, eid, point=None, zlimits=True):
        """predicted (m_idRoom, m_idSpace) for FamilyInstance eid with its origin at point (default: stored origin), in 3D: a room/space r
        holds P when P.xy is in the same circuit of r's last-phase plan as r's seed and P.z is inside r's vertical extent (rme_basic 2018:
        a riser on one level stores three rooms of three levels by height). Rooms/spaces are told apart by header category (both are class
        RoomElem). Refusal when undecidable (thickness band, undecoded circuit, z on a limit, several hits, missing phase/topology)."""
        if self.cls.get(eid) != 'FamilyInstance': raise Refusal('element %d is %s, not a FamilyInstance' % (eid, self.cls.get(eid)))
        pt = tuple(point or self.fi_point(eid))
        if self.last_phase is None and self.room_levels: raise Refusal('file has rooms/spaces but its last phase is not decoded')
        hit = (set(), set())
        inplan = {r for pl in self.plans for r in pl.rooms}
        for r, c in self.cls.items():      # a placed room/space of the last phase that no decoded plan lists: its region is unknown
            if c != 'RoomElem' or r in inplan or self.room_seed(r) is None or _eid(self.f[r].get('m_areaSchemeId')) is not None: continue
            if _eid(self.f[r].get('m_levelId')) is None: continue      # unplaced room (no level, seed 0,0: rme_basic 2017 576008/576021): no region
            if _eid(self.f[r].get('m_phaseId')) not in (None, self.last_phase): continue
            try: lo, hi = self.zrange(r)
            except Refusal: lo, hi = float('-inf'), float('inf')
            if lo - ZTOL <= pt[2] <= hi + ZTOL: raise Refusal('element %d: room/space %d (placed, last phase) is in no decoded plan topology and its height range holds the point' % (eid, r))
        for pl in self.plans:
            live = []; above = []
            for r in pl.rooms:
                if r is None or self.room_seed(r) is None: continue
                if _eid((self.f.get(r) or {}).get('m_areaSchemeId')) is not None: raise Refusal('area %d listed in a phase topology (not witnessed)' % r)
                lo, hi = self.zrange(r)
                # lower limit inclusive: 2020 Residential plumbing at z 0.0 on a room [0, 10] stores that room (6 of 6); upper limit not witnessed
                if zlimits and abs(pt[2] - hi) <= ZTOL and os.environ.get('SPATIAL_UPPER_EXCLUSIVE') != '1': raise Refusal('element %d: z %.6f is on the upper limit of room/space %d [%.6f, %.6f]' % (eid, pt[2], r, lo, hi))
                if lo - ZTOL <= pt[2] < hi: live.append(r)
                elif hi <= pt[2] <= hi + ABOVE_TOP_BAND_FT: above.append(r)
            if above and zlimits:      # Revit stores a room for points ABOVE its computed top (rme_basic 2018 room 575874: air terminals IN up to +0.339 ft); rule not known
                self.band_check_plan(pl, pt); c = pl.cell_of(pt[:2])
                for r in above:
                    if c is not None and pl.seed_in(self.room_seed(r), c):
                        raise Refusal('element %d: z %.6f is within %.1f ft above the top of room/space %d (%.6f): Revit counts some such points as inside (rme_basic 2018 575874, +0.339 ft), vertical tolerance not decided' % (eid, pt[2], ABOVE_TOP_BAND_FT, r, hi))
            if not live: continue
            self.band_check_plan(pl, pt)
            c = pl.cell_of(pt[:2])
            if c is None: continue
            for r in live:
                if pl.seed_in(self.room_seed(r), c): hit[self.kind(r)].add(r)
        for nm, s in (('rooms', hit[0]), ('spaces', hit[1])):
            if len(s) > 1: raise Refusal('element %d: point %r is inside several %s %s (overlapping, redundant or several plans)' % (eid, pt, nm, sorted(s)))
        return (min(hit[0]) if hit[0] else None), (min(hit[1]) if hit[1] else None)

    def predict_room(self, eid, point=None):
        return self.predict_membership(eid, point)[0]


def self_bounding(S, eid):
    """eid hosts segments of a decoded last-phase plan topology and its m_roomBounding flag is set"""
    if str(S.f.get(eid, {}).get('m_roomBounding')) not in ('1', 'True'): return False
    return any(e == eid for pl in S.plans for p, e, si, mj, lr in pl.segments)


def family_of(S, eid):
    sym = _eid(S.f.get(eid, {}).get('m_masterSymbolId'))
    return _eid(S.f.get(sym, {}).get('m_familyId')) if sym is not None else None


def family_check(S, eid):
    """family-level self-check: every other instance of eid's family must also get its stored room/space from the model. Families can
    carry a room calculation point offset (in the family document, not decoded): rme_basic 2018 mechanical equipment 399752 / 422679
    store the NEIGHBOUR space 2.95 / 1.46 ft away. A mate that passes the per-instance check by luck would be mispredicted after a
    move, so one disagreeing instance refuses the whole family. Mates the model refuses (band, limits) do not count either way."""
    fam = family_of(S, eid)
    if fam is None: raise Refusal('element %d: family not decoded (needed for the family-level membership self-check)' % eid)
    cache = S.__dict__.setdefault('_famcheck', {})
    if fam not in cache:
        bad = None
        for e, c in S.cls.items():
            if c != 'FamilyInstance' or e == eid or family_of(S, e) != fam: continue
            try: m = S.predict_membership(e, zlimits=False)      # z-limit refusals off: a mate just above a room top still shows its space disagreement
            except Refusal: continue
            if m != S.stored_membership(e): bad = (e, S.stored_membership(e), m); break
        cache[fam] = bad
    if cache[fam]: raise Refusal('element %d: family %d instance %d stores %s where the model says %s (room calculation point offset or stale value): family refused' % ((eid, fam) + cache[fam]))


def membership_change(S, eid, new_point):
    """solver entry for a MOVE of FamilyInstance eid to new_point (absolute xyz of its origin):
    -> {} when the stored room/space stays right, {'m_idRoom': (old, new), 'm_idSpace': (old, new)} entries for what Revit rewrites,
    or Refusal. Self-check first: the model must reproduce the instance's STORED membership at its current point (category behaviour,
    vertical extent, phase all included implicitly); any disagreement refuses (never guess)."""
    st = S.stored_membership(eid)
    if self_bounding(S, eid):
        # G1C: an instance that is itself a room boundary (its own segments in a decoded plan topology, m_roomBounding 1) is a hole in
        # the room, never inside it: 514/514 such instances store no room/space (columns, 2017/2018/2020/2023 Autodesk samples), and
        # Revit's own move of column 202763 (twin g2w20col, 2020) changed only the column record (topology left as it was, room None).
        if st != (None, None): raise Refusal('element %d is room-bounding but stores %s: not witnessed' % (eid, st))
        return {}
    now = S.predict_membership(eid)
    if now != st: raise Refusal('element %d: the membership model does not reproduce the stored room/space %s at the current point (model %s); not understood for this instance' % (eid, st, now))
    family_check(S, eid)
    new = S.predict_membership(eid, tuple(new_point))
    out = {}
    for i, nm in ((0, 'm_idRoom'), (1, 'm_idSpace')):
        if new[i] == st[i]: continue
        if st[i] is None: raise Refusal('element %d stores no %s but its new point is in %d: whether Revit tracks this category (furniture stores none in 2020 Residential) and the header deletion-list growth are not witnessed' % (eid, nm, new[i]))
        if new[i] is None: raise Refusal('element %d leaves %s %d for no room/space: header deletion-list shrink not witnessed' % (eid, nm, st[i]))
        out[nm] = (st[i], new[i])
    return out


def deletion_list_rewrite(raw, old, new):
    """header ElementParents.m_deletion bytes [u32 count][count ids of width W] with id old replaced by new, ids re-sorted ascending
    (G1B: 2020 Residential 194/194 lists sorted; c7firm20 Revit rewrote the room entry in place). Refusal unless old occurs exactly once."""
    import struct
    if len(raw) < 4: raise Refusal('deletion list too short')
    n = struct.unpack_from('<I', raw, 0)[0]
    if n == 0 or (len(raw) - 4) % n: raise Refusal('deletion list layout not understood (len %d, count %d)' % (len(raw), n))
    W = (len(raw) - 4) // n
    if W not in (4, 8): raise Refusal('deletion list id width %d not understood' % W)
    fmt = '<%d%s' % (n, 'I' if W == 4 else 'Q')
    ids = list(struct.unpack_from(fmt, raw, 4))
    if ids != sorted(ids): raise Refusal('deletion list is not sorted (G1B not witnessed for unsorted lists)')
    if ids.count(old) != 1 or new in ids: raise Refusal('deletion list does not hold room/space %d exactly once (or already holds %d)' % (old, new))
    ids[ids.index(old)] = new
    return raw[:4] + struct.pack(fmt, *sorted(ids))


def deletion_list_remove(raw, old):
    """header ElementParents.m_deletion bytes with id old dropped (count - 1, rest kept sorted): the room-delete cascade of a member
    instance (prediction pre-registered as g4w20rdel; NOT yet witnessed: callers must keep it behind a refusal until the twin agrees).
    Shrinks the field by one id width: the writer must support a length change of this header field."""
    import struct
    if len(raw) < 4: raise Refusal('deletion list too short')
    n = struct.unpack_from('<I', raw, 0)[0]
    if n == 0 or (len(raw) - 4) % n: raise Refusal('deletion list layout not understood (len %d, count %d)' % (len(raw), n))
    W = (len(raw) - 4) // n
    if W not in (4, 8): raise Refusal('deletion list id width %d not understood' % W)
    ids = list(struct.unpack_from('<%d%s' % (n, 'I' if W == 4 else 'Q'), raw, 4))
    if ids != sorted(ids): raise Refusal('deletion list is not sorted (G1B not witnessed for unsorted lists)')
    if ids.count(old) != 1: raise Refusal('deletion list does not hold %d exactly once' % old)
    ids.remove(old)
    return struct.pack('<I', n - 1) + struct.pack('<%d%s' % (n - 1, 'I' if W == 4 else 'Q'), *ids)


def membership_patches(S, eid, change, id_width, hdr_deletion_raw):
    """change-set entries for rvtedit (part, field name, occurrence, bytes): record m_idRoom/m_idSpace and the header deletion list"""
    import struct
    out = []; raw = hdr_deletion_raw
    for nm, (old, new) in sorted(change.items()):
        out.append(('rec', 'FamInstDesignPropertyManager.' + nm, 0, struct.pack('<I' if id_width == 4 else '<Q', new)))
        raw = deletion_list_rewrite(raw, old, new)
    if change: out.append(('hdr', 'ElementParents.m_deletion', 0, raw))
    return out
