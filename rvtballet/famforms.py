"""Family-editor forms (.rfa) rebuilt from their stored definitions when the file has no saved graphics for them.

Revit saves the evaluated mesh of every form; families written by other tools (extracted from projects, upgraded/lifted
copies) carry only the definition, so the viewer drew nothing. Stored data used (Revit 2020-2026 records):
  VarSketch.m_userId            -> the form the sketch belongs to; m_pPlane {m_origin, m_xVec, m_yVec} = sketch plane
  VarSketch.m_elemIdsPairSet    -> the sketch's CurveElem ids (m_absorbedCurves: the same curves inline, fallback)
  ExtrusionElem doubles         -1001800 start / -1001801 end offset along the sketch normal
  BlendElem doubles             -1001804 bottom / -1001805 top offset; two sketches (lower id = base)
  SweepElem.m_pathSketchId      -> path sketch; the other sketch = profile (already placed in its plane at the path)
  ints                          -1006205 Visible (0 = hidden form); voids are not identified yet (drawn as solids)
Fidelity is 'param' (rebuilt from stored parameters: no voids/joins/parameter re-evaluation)."""
import os
import numpy as np
from . import geom
from .build_util import g

P_EXT_START, P_EXT_END = -1001800, -1001801
P_BLEND_BOTTOM, P_BLEND_TOP = -1001804, -1001805
P_VISIBLE = -1006205
FORM_CLASSES = ('ExtrusionElem', 'BlendElem', 'SweepElem')


def _eid(ctx, v):
    try: return ctx.eid_int(v)
    except Exception: pass
    s = str(v)
    return int(s[4:-1]) if s.startswith('EID(') else (v if isinstance(v, int) else None)


def _raw_id(v):
    s = str(v)
    if s.startswith('EID('): s = s[4:-1]
    try: return int(s)
    except Exception: return None


def _signed(pid):
    return pid - (1 << 64) if pid >= 1 << 63 else (pid - (1 << 32) if pid >= 1 << 31 else pid)


def params(ctx, fields, kind='Double'):
    out = {}
    for p in ((fields.get('m_pParamValueSet' + kind) or {}).get('obj') or {}).get('m_paramSet') or []:
        pid = _raw_id(p.get('m_paramId'))                         # built-in parameter ids are negative: never through eid_int (it maps them to invalid)
        if pid is not None: out[_signed(pid)] = p.get('m_value')
    return out


def _sketches(ctx):
    idx = getattr(ctx, '_form_sketches', None)
    if idx is None:
        idx = {}
        for e, r in ctx.recs.items():
            if r.get('class') == 'VarSketch':
                u = _eid(ctx, r['fields'].get('m_userId'))
                if u is not None: idx.setdefault(u, []).append(e)
        for v in idx.values(): v.sort()
        ctx._form_sketches = idx
    return idx


def sketch(ctx, sid):
    """-> (origin, x, y, n, [closed 3D loops], [open 3D chains]) of a VarSketch, or None"""
    from .build import curve_pts, record_curves
    r = ctx.recs.get(sid)
    if not r: return None
    f = r['fields']; pl = (f.get('m_pPlane') or {}).get('obj') or {}
    if not pl.get('m_xVec'): return None
    o = np.array(pl.get('m_origin') or [0, 0, 0], float); x = np.array(pl['m_xVec'], float); y = np.array(pl['m_yVec'], float)
    n = np.cross(x, y); n /= max(np.linalg.norm(n), 1e-12)
    curves = []
    for it in ((f.get('m_elemIdsPairSet') or {}).get('obj') or {}).get('m_data') or []:
        c = ctx.recs.get(_eid(ctx, it.get('m_elementId')))
        if not c or c.get('class') != 'CurveElem': continue
        p = curve_pts(g(c['fields'], 'm_pCurveDriver', 'm_pCrv'))
        if p is not None and len(p) > 1: curves.append(np.asarray(p, float))
    src = 'elems'
    if not curves:
        curves = record_curves({'a': f.get('m_absorbedCurves') or []}); src = 'absorbed'
    if os.environ.get('FAMFORMS_DEBUG'): print('famforms sketch', sid, src, len(curves), 'recs has CurveElem:', sum(1 for it in ((f.get('m_elemIdsPairSet') or {}).get('obj') or {}).get('m_data') or [] if (ctx.recs.get(_eid(ctx, it.get('m_elementId'))) or {}).get('class') == 'CurveElem'), flush=True)
    if not curves: return None
    chains = geom.chain_loops(curves, tol=1e-4)
    deg = _end_degree(curves)
    closed = [c for c in chains if len(c) >= 3 and _is_closed(c, deg)]
    opened = [c for c in chains if not (len(c) >= 3 and _is_closed(c, deg))]
    return o, x, y, n, closed, opened


def _key(p):
    return tuple(np.round(np.asarray(p, float) / 1e-4).astype(np.int64))


def _end_degree(curves):
    """how many curve ends meet at each end point (a closed curve such as a full circle counts twice at its seam)"""
    d = {}
    for c in curves:
        for p in (c[0], c[-1]): d[_key(p)] = d.get(_key(p), 0) + 1
    return d


def _is_closed(loop, deg):
    """open chains end at a curve end nothing else meets (degree 1); chain_loops drops a closed loop's repeated seam point,
    so its last point is an interior point (degree 0 or 2)"""
    return deg.get(_key(loop[0]), 0) != 1 and deg.get(_key(loop[-1]), 0) != 1


def _to2d(P, o, x, y):
    return np.c_[(P - o) @ x, (P - o) @ y]


def _hidden(ctx, fields):
    return params(ctx, fields, 'Int').get(P_VISIBLE) == 0          # m_cutting is not the void flag: Revit saves visible solid meshes for m_cutting = 1 forms (baluster end blocks)


def _place(m, o, x, y, n):
    m.v = o + m.v[:, :1] * x + m.v[:, 1:2] * y + m.v[:, 2:3] * n
    return m


def extrusion_geom(ctx, e, r):
    f = r['fields']
    if _hidden(ctx, f): return None
    sk = _sketches(ctx).get(e)
    if not sk: return None
    s = sketch(ctx, sk[0])
    if not s or not s[4]: return None
    o, x, y, n, loops, _ = s
    dp = params(ctx, f)
    z0, z1 = float(dp.get(P_EXT_START, 0.0) or 0.0), float(dp.get(P_EXT_END, 1.0) or 0.0)
    if abs(z1 - z0) < 1e-9: return None
    from .build import group_loops
    m = geom.Mesh()
    for outer, holes in group_loops([_to2d(l, o, x, y) for l in loops]):
        m.add(geom.prism([outer] + list(holes), min(z0, z1), max(z0, z1)))
    return (_place(m, o, x, y, n), 'param') if len(m.v) else None


def _resample(loop, k):
    """closed 2D/3D loop -> k points evenly spaced by arc length"""
    L = np.vstack([loop, loop[:1]]); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    if d[-1] <= 0: return np.repeat(loop[:1], k, 0)
    t = np.linspace(0, d[-1], k, endpoint=False)
    return np.stack([np.interp(t, d, L[:, j]) for j in range(L.shape[1])], 1)


def _loft(A, B):
    """side quads between two closed loops of equal length (Kx3) -> Mesh"""
    k = len(A); i = np.arange(k); j = (i + 1) % k
    v = np.vstack([A, B]); f = np.vstack([np.c_[i, j, j + k], np.c_[i, j + k, i + k]])
    return geom.Mesh(v, f)


def _cap(loop2, o, x, y, n, z):
    pts, idx = geom.polygon_tris([loop2])
    return geom.Mesh(o + pts[:, :1] * x + pts[:, 1:2] * y + z * n, idx)


def blend_geom(ctx, e, r):
    f = r['fields']
    if _hidden(ctx, f): return None
    sk = _sketches(ctx).get(e) or []
    if len(sk) < 2: return None
    a, b = sketch(ctx, sk[0]), sketch(ctx, sk[1])
    if not a or not b or not a[4] or not b[4]: return None
    dp = params(ctx, f)
    zb, zt = float(dp.get(P_BLEND_BOTTOM, 0.0) or 0.0), float(dp.get(P_BLEND_TOP, 1.0) or 0.0)
    o, x, y, n = a[:4]
    la = max(a[4], key=lambda l: len(l)); lb = max(b[4], key=lambda l: len(l))
    A2, B2 = _to2d(la, o, x, y), _to2d(lb, o, x, y)          # the top sketch lies in the same plane family: project both into the base plane
    k = max(48, len(A2), len(B2))
    RA, RB = _resample(A2, k), _resample(B2, k)
    if np.sign(_area(RA)) != np.sign(_area(RB)): RB = RB[::-1]
    sh = int(np.argmin(np.linalg.norm(RB - RA[0], axis=1))); RB = np.roll(RB, -sh, axis=0)
    A3 = o + RA[:, :1] * x + RA[:, 1:2] * y + zb * n; B3 = o + RB[:, :1] * x + RB[:, 1:2] * y + zt * n
    m = _loft(A3, B3); m.add(_cap(A2, o, x, y, n, zb)); m.add(_cap(B2, o, x, y, n, zt))
    return m, 'param'


def _area(P):
    return 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])


def sweep_geom(ctx, e, r):
    f = r['fields']
    if _hidden(ctx, f): return None
    psid = _eid(ctx, f.get('m_pathSketchId'))
    pd = f.get('m_profileData') or {}
    sk = [s for s in (_sketches(ctx).get(e) or []) if s != psid]
    psk = _eid(ctx, pd.get('m_profileSketchId'))
    if psk in ctx.recs: sk = [psk] + [s for s in sk if s != psk]
    path = sketch(ctx, psid) if psid in ctx.recs else None
    if path:
        chains = path[4] + path[5]; closed_ids = {id(c) for c in path[4]}
    else:                                                         # picked path: the curve the profile plane sits on (ProfileRefPlane.m_curveElemId)
        from .build import curve_pts
        rp = ctx.recs.get(_eid(ctx, pd.get('m_profileRefPlaneId')))
        cv = ctx.recs.get(_eid(ctx, rp['fields'].get('m_curveElemId'))) if rp else None
        cp = curve_pts(g(cv['fields'], 'm_pCurveDriver', 'm_pCrv')) if cv else None
        chains = [np.asarray(cp, float)] if cp is not None and len(cp) > 1 else []; closed_ids = set()
    if not chains: return None
    P = max(chains, key=lambda c: len(c))
    closed_path = id(P) in closed_ids
    if closed_path: P = np.vstack([P, P[:1]])
    if len(P) < 2: return None
    prof = sketch(ctx, sk[0]) if sk else None
    loop = max(prof[4], key=lambda l: len(l)) if prof and prof[4] else profile_family_loop(ctx, pd, P)
    if loop is None: return None
    # the profile lies in a plane across the path at some point Q of segment k (Revit's profile placement): find it, then sweep
    # one straight piece per path segment, the profile turned by the minimal rotation from segment k's direction to each segment's
    T = np.diff(P, axis=0); Ls = np.linalg.norm(T, axis=1); keep = Ls > 1e-9; P = np.vstack([P[:1], P[1:][keep]]); T = T[keep] / Ls[keep][:, None]
    if not len(T): return None
    c = loop.mean(0); best = None
    for k in range(len(T)):
        t = float(np.clip((c - P[k]) @ T[k], 0, np.linalg.norm(P[k + 1] - P[k]))); q = P[k] + T[k] * t; d = np.linalg.norm(c - q)
        if best is None or d < best[0]: best = (d, k, q)
    _, k0, Q = best
    rel = loop - Q
    def rot(a, b):
        v = np.cross(a, b); s_ = np.linalg.norm(v); c_ = float(np.clip(a @ b, -1, 1))
        if s_ < 1e-9:
            if c_ > 0: return np.eye(3)
            u = np.cross(a, [0, 0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0, 0]); u /= np.linalg.norm(u)
            return 2 * np.outer(u, u) - np.eye(3)                 # opposite directions: half turn about a perpendicular axis
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        return np.eye(3) + vx + vx @ vx * ((1 - c_) / (s_ * s_))
    Rs = [None] * len(T); Rs[k0] = np.eye(3)
    for k in range(k0 + 1, len(T)): Rs[k] = rot(T[k - 1], T[k]) @ Rs[k - 1]
    for k in range(k0 - 1, -1, -1): Rs[k] = rot(T[k + 1], T[k]) @ Rs[k + 1]
    m = geom.Mesh(); kk = max(24, len(loop))
    for k in range(len(T)):
        prf = rel @ Rs[k].T
        A = _resample(P[k] + prf, kk); B = _resample(P[k + 1] + prf, kk)
        m.add(_loft(A, B)); m.add(geom.Mesh(*_cap_3d(A))); m.add(geom.Mesh(*_cap_3d(B)))
    return m, 'param'


def profile_family_loop(ctx, pd, P):
    """sweep profile from a loaded profile family (m_profileData: m_profileFamSymId, m_profileRefPlaneId, offsets, angle, flip):
    the symbol's outline curves (its local XY) placed across the path at the profile plane's position (ProfileRefPlane
    m_curveElemId + m_positionDbl), local Y = up (world Z unless the path is vertical), local X = horizontal across the path"""
    from .build import record_curves, curve_pts
    sym = ctx.recs.get(_eid(ctx, pd.get('m_profileFamSymId')))
    if not sym: return None
    loops = [l for l in geom.chain_loops(record_curves(sym['fields']), tol=1e-4) if len(l) >= 3]
    if not loops: return None
    L = max(loops, key=lambda l: float(np.ptp(l[:, :2], axis=0).prod()))[:, :2].astype(float)
    if pd.get('m_flippedX'): L[:, 0] = -L[:, 0]
    a = float(pd.get('m_angle') or 0.0)
    if a: c_, s_ = np.cos(a), np.sin(a); L = L @ np.array([[c_, s_], [-s_, c_]])
    L = L + [float(pd.get('m_xOffset') or 0.0), float(pd.get('m_yOffset') or 0.0)]
    Q, t = None, None
    rp = ctx.recs.get(_eid(ctx, pd.get('m_profileRefPlaneId')))
    if rp:
        cv = ctx.recs.get(_eid(ctx, rp['fields'].get('m_curveElemId')))
        cp = curve_pts(g(cv['fields'], 'm_pCurveDriver', 'm_pCrv')) if cv else None
        if cp is not None and len(cp) > 1:
            cp = np.asarray(cp, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(cp, axis=0), axis=1))]
            u = float(rp['fields'].get('m_positionDbl') or 0.0) * d[-1]; k = int(np.clip(np.searchsorted(d, u) - 1, 0, len(cp) - 2))
            seg = cp[k + 1] - cp[k]; ln = max(np.linalg.norm(seg), 1e-12)
            Q = cp[k] + seg * (u - d[k]) / ln; t = seg / ln
    if Q is None:
        Q = P[0]; t = (P[1] - P[0]) / max(np.linalg.norm(P[1] - P[0]), 1e-12)
    up = np.array([0, 0, 1.0]) if abs(t[2]) < 0.9 else np.array([1.0, 0, 0])
    yd = up - t * (up @ t); yd /= np.linalg.norm(yd); xd = np.cross(yd, t)          # profile X (checked against the saved PFC channel mesh)
    return Q + L[:, :1] * xd + L[:, 1:2] * yd


def _cap_3d(ring):
    c = ring.mean(0); _, _, vt = np.linalg.svd(ring - c); x, y = vt[0], vt[1]
    pts, idx = geom.polygon_tris([np.c_[(ring - c) @ x, (ring - c) @ y]])
    return c + pts[:, :1] * x + pts[:, 1:2] * y, idx


def _coloured(fn):
    """the form's own material colour (m_materialId), as the viewer does for floors and roofs"""
    def run(ctx, e, r):
        res = fn(ctx, e, r)
        if not res or not res[0]: return res
        try:
            from .build import material_rgb
            col = material_rgb(ctx, _eid(ctx, r['fields'].get('m_materialId')))
        except Exception: col = None
        return (geom.Multi([(res[0], col)]) if col else res[0]), res[1]
    run.__name__ = fn.__name__
    return run


BUILDERS = {'ExtrusionElem': _coloured(extrusion_geom), 'BlendElem': _coloured(blend_geom), 'SweepElem': _coloured(sweep_geom)}
