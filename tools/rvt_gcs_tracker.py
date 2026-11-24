"""c4x-opusadds 2026-11-24: GCSTracker grid-intersection cache update for a grid ADD (research; used by rvt_add_grid_gen4 under
RVTBALLET_GRID_TRACKER=1).

Rule learned from Revit 2023 (Autodesk rst_basic 2023: Revit-saved base vs Revit's own Grid.Create, decoded record 103632) and
checked offline on both files: m_gridIntersections = every pair of grids whose plan SEGMENTS (plane origin + u * xVec, u inside the
plane envelope) intersect; entry = (m_x, m_y, m_minZ, m_maxZ, m_grid0 < m_grid1) with z = overlap of the two envelopes' v ranges;
list sorted by EXACT (x, y) doubles. Recomputed lists equal the stored ones (39/39, 42/42, rme 2021 84/84 pairs, values within 1e-9;
not bit-exact: Revit's kernel rounds differently, so ties on x inside one grid's group are ordered by Revit's own last-bit noise). m_colGridMap: each tracked element references every intersection at minimal plan distance
(ties kept); 159/159 entries obey it. Adding a grid therefore re-associates any element nearer to a new intersection; that part is
NOT implemented: tracker_patch REFUSES when any tracked element would be as near or nearer to a new intersection than to its current one.
Old entries are kept byte-for-byte; only the new grid's entries are inserted and the count raised."""
import os, sys, struct, math, bisect
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..')]
MARGIN_FT = 0.5      # a new intersection must be at least this much farther than an element's current nearest intersection


def _fast():
    from rvtballet import rvtfile as fi
    fi._tune(); fi._paths()
    import rvt_fast
    return rvt_fast


def _find(o, key):
    st = [o]
    while st:
        x = st.pop()
        if isinstance(x, dict):
            if key in x: yield x[key]
            st.extend(x.values())
        elif isinstance(x, list): st.extend(x)


def _plane(f):
    st = [f]
    while st:
        o = st.pop()
        if isinstance(o, dict):
            if 'm_origin' in o and 'm_xVec' in o: return o
            st.extend(o.values())
        elif isinstance(o, list): st.extend(o)


def grid_geoms(path, ids):
    """{grid id: {'o': origin xyz, 'd': xVec, 'u': (u0, u1) in-plane extent, 'v': (v0, v1) vertical extent}}"""
    x = _fast().extract(path, only_ids=list(ids), want_all=True); G = {}
    for (e, c), r in x['recs'].items():
        if c != 'Grid' or e in G: continue
        P = _plane(r['fields']); env = next(_find(r['fields'], 'm_Envelope'))['m_corners']
        G[e] = dict(o=list(P['m_origin']), d=list(P['m_xVec']), u=(env[0][0], env[1][0]), v=(env[0][1], env[1][1]))
    return G


def intersect(a, b):
    (ox, oy), (dx, dy) = a['o'][:2], a['d'][:2]; (px, py), (ex, ey) = b['o'][:2], b['d'][:2]
    den = dx * ey - dy * ex
    if abs(den) < 1e-9: return None
    t = ((px - ox) * ey - (py - oy) * ex) / den; s = ((px - ox) * dy - (py - oy) * dx) / den
    if not (a['u'][0] - 1e-9 <= t <= a['u'][1] + 1e-9 and b['u'][0] - 1e-9 <= s <= b['u'][1] + 1e-9): return None
    za = (a['o'][2] + a['v'][0], a['o'][2] + a['v'][1]); zb = (b['o'][2] + b['v'][0], b['o'][2] + b['v'][1])
    return (ox + t * dx, oy + t * dy, max(za[0], zb[0]), min(za[1], zb[1]))


def _key(x, y): return (x, y)      # Revit sorts by the EXACT doubles (rme_basic 2021 witness: x -12.140000000000015 sorts before -12.14 whatever y)


def tracker_patch(path, rec, log, tracker_fields, new_id, new_geom):
    """rec/log = rvtgen template of the GCSTracker; tracker_fields = its decoded fields (rvt_fast); returns (new record bytes,
    number of inserted entries). Raises SystemExit('REFUSED: ...') whenever the rule's preconditions do not hold."""
    xs = [o for n, o, e, _ in log if n == 'GridIntersection.m_x']
    gi = tracker_fields.get('m_gridIntersections')      # ids decode as EID objects: compare through int()
    if not isinstance(gi, list) or not gi or not xs: raise SystemExit('REFUSED: GCSTracker grid-intersection list not found; nothing written')
    o0 = min(xs); cnt = struct.unpack_from('<I', rec, o0 - 4)[0]
    stored = [struct.unpack_from('<4d2I', rec, o0 + 40 * k) for k in range(cnt)]
    if cnt != len(gi) or [(s[4], s[5]) for s in stored] != [(int(e['m_grid0']), int(e['m_grid1'])) for e in gi]:
        raise SystemExit('REFUSED: GCSTracker list bytes do not match its decoded fields (count %d vs %d); nothing written' % (cnt, len(gi)))
    keys = [_key(s[0], s[1]) for s in stored]
    if keys != sorted(keys): raise SystemExit('REFUSED: GCSTracker intersections are not in (x, y) order (rule not known for this file); nothing written')
    gids = sorted({s[4] for s in stored} | {s[5] for s in stored})
    G = grid_geoms(path, gids)
    if set(G) != set(gids): raise SystemExit('REFUSED: some tracked grids could not be decoded; nothing written')
    # the rule must reproduce the stored list on this file before we extend it
    calc = sorted(((r[0], r[1], r[2], r[3], a, b) for i, a in enumerate(gids) for b in gids[i + 1:] for r in [intersect(G[a], G[b])] if r),
                  key=lambda t: _key(t[0], t[1]))
    cm = {(t[4], t[5]): t for t in calc}
    if set(cm) != {(s[4], s[5]) for s in stored} or any(abs(cm[(s[4], s[5])][k] - s[k]) > 1e-9 for s in stored for k in range(4)):
        raise SystemExit('REFUSED: recomputing the stored grid intersections from grid geometry does not reproduce the tracker (rule does not hold here); nothing written')
    new = []
    for gid in gids:
        r = intersect(G[gid], new_geom)
        if r: new.append((r[0], r[1], r[2], r[3], min(gid, new_id), max(gid, new_id)))
    if any(t[2] > t[3] for t in new): raise SystemExit('REFUSED: a new intersection has an empty vertical overlap; nothing written')
    # column / tracked-element association must not change (Revit would re-associate; not implemented)
    pts = [(t[0], t[1]) for t in new]
    for c in tracker_fields.get('m_colGridMap') or []:
        refs = c['second']['m_gridIntRefArray']
        if not refs: continue
        o = refs[0]['obj']; ri = o['m_oRefInt']['obj']; off = {int(m['first']): m['second'] for m in o.get('m_gridOffsetInfoMap', [])}
        g0, g1 = int(ri['m_grid0']), int(ri['m_grid1'])
        if g0 not in G or g1 not in G: raise SystemExit('REFUSED: tracked element %s refers to an unknown grid; nothing written' % c['first'])
        a0 = abs(G[g0]['d'][0]) < 1e-6      # g0 runs along y (constant x): its offset is an x offset
        if abs(G[g0]['d'][0] * G[g1]['d'][1] - G[g0]['d'][1] * G[g1]['d'][0]) < 0.999 or len(off) != 2:
            raise SystemExit('REFUSED: tracked element %s is on non-orthogonal grids (position rule only known for orthogonal grids); nothing written' % c['first'])
        gv, gh = (g0, g1) if a0 else (g1, g0)
        p = (ri['m_x'] + off.get(gv, 0.0), ri['m_y'] + off.get(gh, 0.0)); cur = math.dist(p, (ri['m_x'], ri['m_y']))
        if pts and min(math.dist(p, q) for q in pts) <= cur + MARGIN_FT:
            raise SystemExit('REFUSED: the new grid would become the nearest grid intersection of tracked element %s (Revit re-associates it; not implemented); nothing written' % c['first'])
    out = list(stored)
    for t in new:
        out.insert(bisect.bisect_right([_key(s[0], s[1]) for s in out], _key(t[0], t[1])), t)
    body = bytearray(rec[:o0 - 4]) + struct.pack('<I', len(out))
    for t in out:
        old = [s for s in stored if s is t]
        body += rec[o0 + 40 * stored.index(t):o0 + 40 * stored.index(t) + 40] if old else struct.pack('<4d2I', *t)
    body += rec[o0 + 40 * cnt:]
    return bytes(body), len(new)
