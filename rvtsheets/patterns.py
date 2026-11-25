"""Fill patterns -> explicit hatch segments clipped to a region (exact, renderer independent).
FillPattern grids (FillPatternElem.m_pFillPattern.m_gridsArr): angle, origin (u,v), deltas = (shift along the line, offset between lines),
segments (dash/space lengths along the line, empty = continuous). Drafting patterns (target 0) are sized on paper (feet of paper),
model patterns (target 1) in model feet. Region coordinates are view u,v in model feet; paper size = model * (1/scale)."""
import math, os
import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString
from shapely.ops import unary_union

MAX_LINES = 4000


def region(loops):
    """closed loops -> shapely (Multi)Polygon with even-odd holes"""
    polys = []
    for l in loops:
        if len(l) < 3: continue
        try:
            p = Polygon([tuple(q[:2]) for q in l])
            if not p.is_valid: p = p.buffer(0)
            if p.area > 1e-12: polys.append(p)
        except Exception: pass
    if not polys: return None
    # even-odd: symmetric difference of all loops
    g = polys[0]
    for p in polys[1:]: g = g.symmetric_difference(p)
    return g


WORLD_UV = None      # (u, v) of the world origin in the current view: model patterns (target != 0) keep their phase relative to it (Commercial 'Brick' parapet: head joints fall outside the 0.3 ft layer)
ANCHOR = None         # (unit normal, offset) set by ViewDrawer._wall_layers around the hatch of one layer strip
CLIP = None         # shapely geometry set by ViewDrawer.draw while drawing a cropped view: hatching stops at the crop (+5%)


MAX_DASHES = 600000
DOT_MM = float(os.environ.get('RVT_DOT_MM', str(0.95 * 25.4 / 72)))      # a zero-length dash (stipple dot) is a 0.95 pt (0.335 mm) paper dash along the pattern line, round caps, hatch pen width: Revit 2022-2026 PDFs (Snowdon S600 1234 dots mean 0.950 pt, rst_basic 5929 dots 0.946 pt, at every scale); was 0.15 mm + 0.34 mm blobs fitted to the PNG export
SKIPPED = __import__('collections').Counter()


def hatch(geom, pattern, scale, view_rot=0.0):
    """pattern dict (decode.fill_patterns) -> list of segments [[u0,v0],[u1,v1]] in view coordinates"""
    if geom is None or geom.is_empty or not pattern or pattern.get('solid'): return []
    if CLIP is not None:
        # 2020 Commercial 1:8 detail: surface and topography hatches over whole surfaces made 30 M segments (563 of 569 s)
        geom = geom.intersection(CLIP)
        if geom.is_empty: return []
    k0 = scale if pattern.get('target', 0) == 0 else 1.0
    minx, miny, maxx, maxy = geom.bounds
    # a hatch region that is huge compared with the pattern spacing would emit millions of segments (topography under a detail view):
    # keep the part within 2000 pattern lines of its centre (the sheet/crop clips the rest anyway)
    spacing = min([abs(g['offset']) * k0 for g in pattern.get('grids') or [] if abs(g['offset']) > 1e-9] or [1.0])
    if max(maxx - minx, maxy - miny) / spacing > 3000:
        from shapely.geometry import box
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2; r = 1500 * spacing
        geom = geom.intersection(box(cx - r, cy - r, cx + r, cy + r))
        if geom.is_empty: return []
    k = scale if pattern.get('target', 0) == 0 else 1.0           # drafting patterns: paper feet -> model feet
    out = []
    minx, miny, maxx, maxy = geom.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2; R = math.hypot(maxx - minx, maxy - miny) / 2 + 1e-9
    for g in pattern.get('grids') or []:
        a = g['angle'] + view_rot
        d = np.array([math.cos(a), math.sin(a)]); nrm = np.array([-d[1], d[0]])
        off = abs(g['offset']) * k; shift = g['shift'] * k
        if g['offset'] < 0 and os.environ.get('RVT_PAT_NEGOFF', '1') == '1': shift = -shift       # line j sits at j * (offset, shift): mirroring the offset mirrors the shift (Revit Concrete triangles close)
        if off <= 1e-12: continue
        o = np.array(g['origin'][:2], float) * k
        if WORLD_UV is not None and pattern.get('target', 0) != 0 and not view_rot: o = o + np.array(WORLD_UV)
        if ANCHOR is not None and pattern.get('target', 0) != 0:        # wall layer strip: the model pattern starts at the layer's face along the wall normal (Revit 'Brick' on the 0.3 ft parapet layer shows no head joints)
            n_, e_ = ANCHOR; o = o - n_ * float(o @ n_) + n_ * e_
        # lines: o + j*(offset*nrm + shift*d) + t*d
        jc = float((np.array([cx, cy]) - o) @ nrm) / off
        n = int(R / off) + 2
        if 2 * n > MAX_LINES: n = MAX_LINES // 2
        segs = [s * k for s in g.get('segments') or []]
        js = np.arange(int(jc) - n, int(jc) + n + 1)
        if not segs:
            bases = o[None, :] + js[:, None] * (off * nrm + shift * d)[None, :]
            tcs = (np.array([cx, cy])[None, :] - bases) @ d
            p0 = bases + (tcs - R)[:, None] * d[None, :]; p1 = bases + (tcs + R)[:, None] * d[None, :]
            lines_arr = np.stack([p0, p1], 1)
        else:
            per = sum(abs(s_) for s_ in segs)
            if per <= 1e-12: continue
            if len(js) * (2 * R / per + 2) * ((len(segs) + 1) // 2) > MAX_DASHES:        # a fine stipple over a big region (1:16 plan floor: 'Sand' millions of dots, 6 GB): not generated
                SKIPPED['dashes'] += 1
                if os.environ.get('RVT_STIPPLE', '1') == '1' and pattern.get('target', 0) == 0: return stipple(geom, scale)
                return []
            bases = o[None, :] + js[:, None] * (off * nrm + shift * d)[None, :]
            tcs = (np.array([cx, cy])[None, :] - bases) @ d
            lines_arr = _dash_endpoints(bases, tcs, R, d, segs, per, k, scale)
        if not len(lines_arr): continue
        lines = shapely.linestrings(lines_arr)
        cl = geom.intersection(shapely.multilinestrings(lines))
        for ls in getattr(cl, 'geoms', [cl]):
            if ls.is_empty or ls.geom_type != 'LineString': continue
            c = list(ls.coords)
            for a_, b_ in zip(c, c[1:]): out.append([list(a_), list(b_)])
    return out


def _real_dashes(lengths, eps):
    """bool mask over the dash entries (even positions) of a pattern period: False for a zero-length dash whose neighbouring gap is 0 and whose neighbouring dash has length (the dot sits on a drawn line end, where Revit shows nothing)"""
    n = len(lengths) // 2 + len(lengths) % 2
    keep = np.ones(n, bool)
    if os.environ.get('RVT_DOT_ON_DASH', '1') != '1': return keep
    for i in range(n):
        if lengths[2 * i] > eps: continue
        for j, gi in ((i - 1, 2 * i - 1), (i + 1, 2 * i + 1)):
            if lengths[gi % len(lengths)] <= eps and lengths[(2 * j) % len(lengths)] > eps: keep[i] = False
    return keep


def _dash_endpoints(bases, tcs, R, d, segs, per, k, scale):
    """Build line/period/dash ordered endpoints using the original float additions."""
    lengths = np.abs(segs)
    dash_lengths = np.where(lengths[::2] > 1e-6 * k,
                            lengths[::2], DOT_MM / 304.8 * scale)
    starts = np.floor((tcs - R) / per) * per
    stops = tcs + R
    keep = _real_dashes(lengths, 1e-6 * k)          # a zero dash touching a drawn dash (Brownsville Soldier: dash 0.83 gap 0 dash 0 gap 0) is no dot
    dash_lengths = dash_lengths[keep]
    chunks = []
    while len(starts):
        # Include spare periods, then test their actual accumulated starts: a
        # closed-form period count can disagree at a floating-point boundary.
        periods = max(1, int(np.ceil(np.max(stops - starts) / per)) + 2)
        steps = np.empty((len(starts), periods * len(segs) + 1))
        steps[:, 0] = starts
        steps[:, 1:] = np.tile(lengths, periods)
        # Seed the accumulation with each line's phase, rather than adding it
        # afterwards, to reproduce every t += abs(segment) of the scalar loop.
        np.cumsum(steps, axis=1, out=steps)
        positions = steps[:, :-1].reshape(len(starts), periods, len(segs))
        rows, cycles = np.nonzero(positions[:, :, 0] < stops[:, None])
        ts = positions[rows, cycles, ::2][:, keep]
        p0 = bases[rows, None, :] + ts[:, :, None] * d
        p1 = bases[rows, None, :] + (ts + dash_lengths)[:, :, None] * d
        chunks.append(np.stack((p0, p1), axis=2).reshape(-1, 2, 2))
        # Usually the spare periods finish every line. Continue in bulk if
        # accumulated roundoff requires more, preserving the while condition.
        active = steps[:, -1] < stops
        starts = steps[active, -1]
        bases = bases[active]
        stops = stops[active]
    return chunks[0] if len(chunks) == 1 else np.concatenate(chunks)


STIPPLE_PER_MM2 = 0.05      # Revit thins very fine stipples (Sand: 0.25 dots / mm2 on paper by definition) to about 0.05 dots / mm2 in its 1:96 plan export (speckled room floors)


def stipple(geom, scale, seed=7):
    """sparse deterministic random dots over a region: stands for a drafting stipple too fine to generate dash by dash"""
    minx, miny, maxx, maxy = geom.bounds
    area_mm2 = geom.area * (304.8 / scale) ** 2
    n = int(min(area_mm2 * STIPPLE_PER_MM2, 150000))
    if n < 1: return []
    rng = np.random.default_rng(int(abs(minx * 1000 + miny * 7000)) % (2 ** 31) + seed)
    m = int(n * (geom.envelope.area / max(geom.area, 1e-12)) * 1.1) + 10
    pts = np.column_stack([rng.uniform(minx, maxx, m), rng.uniform(miny, maxy, m)])
    keep = shapely.contains_xy(geom, pts[:, 0], pts[:, 1])
    pts = pts[keep][:n]
    d = 0.2 / 304.8 * scale
    return [[[float(x), float(y)], [float(x + d), float(y)]] for x, y in pts]
