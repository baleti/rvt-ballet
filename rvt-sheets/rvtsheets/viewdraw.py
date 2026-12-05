"""Stage 3/4: draw the model content of a plan / section / elevation view as 2D primitives in VIEW coordinates
(u, v = model feet along the view's right / up vectors from the view origin).
Pipeline per element: visibility -> saved graphics walked for this view (scene.Walker) -> solids tessellated (reader rvt_mesh) ->
clipped to the view depth range -> cut regions at the cut plane + projected feature edges with hidden-line removal (hlr.DepthBuffer)
-> symbolic 2D curves projected -> styles resolved (style.Resolver)."""
import re, math, collections, time, os, sys
import numpy as np
from .reader import INVALID, ob, ob as ob_, path, wref
IN = 1 / 12.0
from .scene import Walker, ViewCtx
from .hlr import DepthBuffer
from .style import Resolver
from .visibility import Visibility
from .viewrules import property_line_candidate
from . import patterns, gfx
from .visibility import CAT_TYPES, PHASE_IDX, MEP_ABOVE_CUT_CATS, MEP_DISCIPLINES as _MEP_DISC
from . import gfx

FEATURE_ANGLE = math.radians(20)
SIL_SKIP = set(int(x) for x in os.environ.get('RVT_SILSKIP', '-2001340,-2000120,-2000919,-2000123,-2000035').split(',') if x)      # categories without silhouette edges in sections (topography, stairs, roofs: their tessellation facets are not Revit silhouettes)
UNOBSCURED_CATS = {-2009000, -2009003, -2009009, -2009016, -2009017}     # structural rebar, area/path reinforcement, fabric (?)
MEP_SYSTEM_CATS = {-2008044, -2008049, -2008055, -2008050, -2008000, -2008010, -2008016, -2008020}     # pipes / ducts with fittings, accessories, flex: drawn with their system type's graphic overrides
PIPE_CAT = -2008044
PIPE_FITTING_CAT = -2008049
CONDUIT_CAT, CONDUIT_FITTING_CAT = -2008132, -2008128
DUCT_CAT, DUCT_FITTING_CAT, FLEX_DUCT_CAT = -2008000, -2008010, -2008020
NO_SOLID_CLASSES = {'RoomElem', 'AreaElem', 'ZoneElement', 'MassLevelData'}


def _clip_section_box_view(T, sb, O, Mv):
    """cut view-space triangles (uvw = (x - O) @ Mv.T) at a 3D view's section box (model planes: lo <= (x - o).n <= hi per box axis).
    Revit draws only what lies inside the box (2020 rme_basic 'Typical Make Up Air Isometric Detail' on M601: the main duct runs far past it)."""
    if not len(T) or not (sb or {}).get('on') or sb.get('basis') is None: return T
    o = np.asarray(sb['origin'], float); B = np.asarray(sb['basis'], float); O = np.asarray(O, float); M = np.asarray(Mv, float)
    for i in range(3):
        hi, lo = sb['bounds'][i]; n = B[i]; nv = M @ n
        T = _clip_tris_halfspace(T, nv, float(o @ n + hi - n @ O))
        if len(T): T = _clip_tris_halfspace(T, -nv, float(-(o @ n + lo - n @ O)))
        if not len(T): break
    return T


def _clip_tris_halfspace(T, n, d):
    """keep the part of triangles T (k,3,3) with x.n <= d"""
    if not len(T): return T
    s = T @ n - d                                  # (k,3)
    inside = s <= 1e-9
    allin = inside.all(1); none = ~inside.any(1)
    out = [T[allin]]
    part = ~allin & ~none
    for t, ss, ins in zip(T[part], s[part], inside[part]):
        poly = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]; sa, sb = ss[i], ss[(i + 1) % 3]
            if sa <= 1e-9: poly.append(a)
            if (sa <= 1e-9) != (sb <= 1e-9):
                poly.append(a + (b - a) * (sa / (sa - sb)))
        for i in range(1, len(poly) - 1): out.append(np.array([[poly[0], poly[i], poly[i + 1]]]))
    return np.concatenate([o for o in out if len(o)]) if any(len(o) for o in out) else T[:0]


def plan_mat_solid(cid, is_rcp):
    """plans (not reflected ceiling): structural columns, framing and foundations show their face material's solid surface pattern
    (Revit 2023 PDF rst_basic S101: maroon 'Metal - Steel' girders); other categories unverified (RVT_PLAN_MAT_SOLID=0: off)"""
    return not is_rcp and cid in (-2001320, -2001330, -2001300) and os.environ.get('RVT_PLAN_MAT_SOLID', '1') == '1'


def mep_top_w(v, O, Z):
    """MEP plans (discipline mechanical / electrical / plumbing, not a ceiling plan): view depth of the view range top; ducts, pipes and
    their fittings between the cut plane and it are drawn (Revit 2024 PDF Snowdon Plumbing P100) -> float or None"""
    from .visibility import MEP_DISCIPLINES
    r_ = v.get('range') or {}
    if not (v['kind'] == 'plan' and v.get('discipline') in MEP_DISCIPLINES and r_.get('top') is not None and r_.get('plan_view_type') != 2
            and os.environ.get('RVT_MEP_ABOVE_CUT', '1') == '1'): return None
    return (r_['top'] - O[2]) if Z[2] > 0 else (O[2] - r_['top'])


def _bspline(P, k, n):
    """n+1 points of the clamped uniform B-spline of degree k with control points P (de Boor)"""
    P = np.asarray(P, float); m = len(P)
    kn = np.concatenate([np.zeros(k), np.linspace(0, 1, m - k + 1), np.ones(k)])
    out = []
    for t in np.linspace(0, 1, n + 1):
        j = min(max(int(np.searchsorted(kn, t, side='right')) - 1, k), m - 1)
        d = [P[j - k + i].copy() for i in range(k + 1)]
        for r in range(1, k + 1):
            for i in range(k, r - 1, -1):
                den = kn[i + 1 + j - r] - kn[i + j - k]
                al = 0.0 if den == 0 else (t - kn[i + j - k]) / den
                d[i] = (1 - al) * d[i - 1] + al * d[i]
        out.append(d[k])
    return np.asarray(out)


def _clip_seg_rect(a, b, r):
    """2D segment a-b clipped to the rectangle r = (u0, v0, u1, v1) (Liang-Barsky) -> (a', b') or None"""
    a = np.asarray(a, float); d = np.asarray(b, float) - a; t0, t1 = 0.0, 1.0
    for p, q in ((-d[0], a[0] - r[0]), (d[0], r[2] - a[0]), (-d[1], a[1] - r[1]), (d[1], r[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0: return None
        else:
            t = q / p
            if p < 0: t0 = max(t0, t)
            else: t1 = min(t1, t)
            if t0 > t1: return None
    return a + t0 * d, a + t1 * d


def fnd_hidden_dashed(v):
    """structural plans that show hidden lines (m_showHiddenLinesVal 1 by discipline, 2 all): covered foundation edges are dashed
    (RVT_FND_HIDDEN=0: off, every edge solid as before)"""
    return (v.get('kind') == 'plan' and v.get('discipline') == 2 and ((v.get('display') or {}).get('m_model') or {}).get('m_showHiddenLinesVal') in (1, 2)
            and os.environ.get('RVT_FND_HIDDEN', '1') == '1')


def struct_frame_nofloor(v, is_rcp):
    """structural-discipline plans judge framing edges against a depth buffer without floors (RVT_STRUCT_FRAME_NOFLOOR=0: off)"""
    return v.get('kind') == 'plan' and not is_rcp and v.get('discipline') == 2 and os.environ.get('RVT_STRUCT_FRAME_NOFLOOR', '1') == '1'


def _plane_section(T, n, d):
    """segments where triangles T cross the plane x.n = d"""
    s = T @ n - d
    segs = []
    for t, ss in zip(T, s):
        if (ss > 0).all() or (ss < 0).all(): continue
        pts = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]; sa, sb = ss[i], ss[(i + 1) % 3]
            if sa == 0: pts.append(a)
            elif (sa < 0) != (sb < 0) and sb != 0: pts.append(a + (b - a) * (sa / (sa - sb)))
        if len(pts) >= 2 and np.linalg.norm(pts[0] - pts[1]) > 1e-9: segs.append((pts[0], pts[1]))
    return segs


TOPO_TYPERANGES = os.environ.get('RVT_TOPO_TYPERANGES', '0') == '1'
TOPO_FLATSKIP = os.environ.get('RVT_TOPO_FLATSKIP', '1') == '1'
COLMESH_CATS = {-2000100}          # architectural columns
OCC_NOPLANE = os.environ.get('RVT_OCC_NOPLANE', '1') == '1'
OCCLUDER_CATS = {-2000011, -2000032, -2000035, -2000038}          # walls, floors, roofs, ceilings


def _feature_edges(T, fid=None):
    """edges between triangles of different faces (B-rep edges), boundary edges, and sharp edges"""
    if fid is None and os.environ.get('RVT_NO_RUST_RASTER') != '1':
        try:
            import rvt_fast
            E_ = rvt_fast.feature_edges(np.ascontiguousarray(T, dtype=np.float64), math.cos(FEATURE_ANGLE))      # bit-identical (12-15x)
            if E_ is not None: return E_
        except Exception: pass
    R = np.round(np.asarray(T, float), 6).tolist()
    E = {}
    for i, t in enumerate(R):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka, kb = tuple(t[a]), tuple(t[b])
            k = (ka, kb) if ka < kb else (kb, ka)
            E.setdefault(k, []).append(i)
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nl = np.linalg.norm(N, axis=1); nl[nl == 0] = 1; N = N / nl[:, None]
    out = []
    cosmax = math.cos(FEATURE_ANGLE)
    for (ka, kb), ts in E.items():
        if len(ts) == 1: out.append((ka, kb)); continue
        if len(ts) == 2:
            i, j = ts
            if fid is not None and fid[i] != fid[j]: out.append((ka, kb)); continue
            if fid is None and abs(float(N[i] @ N[j])) < cosmax: out.append((ka, kb))
    return np.array(out, float).reshape(-1, 2, 3)


def info_cls_topo(self, eid):
    return (self.vis.info.info.get(eid) or {}).get('cls') in ('SiteSurface', 'TopographySurface')


def _open_cut_fragments(open_, closed, tol=1e-3):
    """open chains of a section cut that are NOT lying on a closed loop's outline: real cut edges of a solid stored as separate open pieces
    (2021 Technical school 'Section Through Main Stair': each stair tread is an open sheet, 100 chains; 2 closed after the gap rule and the
    other 98 were dropped as touching faces, so the flight showed riser ticks only). A fragment on a closed outline (a face touching the
    plane) is still dropped, and so is a straight open run. RVT_CUT_KEEP_OPEN=0 drops all open chains (old behaviour)."""
    if not open_ or os.environ.get('RVT_CUT_KEEP_OPEN', '1') != '1': return []
    try:
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        rim = unary_union([LineString([q[:2] for q in c]) for c in closed if len(c) > 1]).buffer(tol)
        def bent(l):            # a single straight run is a face lying through the plane edge-on (Commercial A-04 canopy / roof: lines Revit does not draw)
            P = np.asarray([q[:2] for q in l], float)
            if len(P) < 3: return False
            d = P[-1] - P[0]; n = float(np.hypot(*d))
            if n < 1e-9: return True
            return float(np.abs((P[:, 0] - P[0, 0]) * d[1] - (P[:, 1] - P[0, 1]) * d[0]).max()) / n > tol * 10
        return [l for l in open_ if len(l) > 1 and bent(l) and not rim.covers(LineString([q[:2] for q in l]))]
    except Exception: return []


def mep_silhouettes(kind, cid):
    """round ducts / pipes / conduits and their fittings are smooth cylinders: draw their silhouette edges in plans (Snowdon HVAC L3) and
    orthographic 3D views (Snowdon HVAC M000 cover: we drew end rings only). RVT_MEP_SIL=0 / RVT_MEP_SIL_3D=0 switch off."""
    if cid not in MEP_ABOVE_CUT_CATS or os.environ.get('RVT_MEP_SIL', '1') != '1': return False
    return kind == 'plan' or (kind == '3d' and os.environ.get('RVT_MEP_SIL_3D', '1') == '1')


def struct_silhouettes(kind, cid):
    """round piles / columns are smooth cylinders too: their silhouette lines in 3D views (Revit 2023 PDF rst_basic S001 'Structure
    (Complete)': the steel pipe piles under the pile caps). RVT_STRUCT_SIL_3D=0 switches off."""
    return kind == '3d' and cid in (-2001300, -2001330) and os.environ.get('RVT_STRUCT_SIL_3D', '1') == '1'


def _silhouette_edges(T):
    """edges shared by two triangles that face opposite ways along the view depth (T: n x 3 x 3 in view coordinates, w = depth)"""
    T = np.asarray(T, float)
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])[:, 2]
    R = np.round(T, 5)
    E = {}
    for i in range(len(T)):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka, kb = tuple(R[i, a]), tuple(R[i, b])
            E.setdefault((ka, kb) if ka < kb else (kb, ka), []).append(i)
    out = [(ka, kb) for (ka, kb), ts in E.items() if len(ts) == 2 and N[ts[0]] * N[ts[1]] < 0]
    return np.array(out, float).reshape(-1, 2, 3)


BELOW_RANGE_CATS = {-2000032, -2000120, -2000919, -2000920, -2000180}     # floors, stairs (runs, landings), ramps


def _clip_polyline_u(P, u0, u1):
    """polyline (n x 2, increasing u) clipped to u0 <= u <= u1 with interpolated end points (a long profile segment has no vertex inside the crop)"""
    out = []
    for a, b in zip(P[:-1], P[1:]):
        lo, hi = max(u0, min(a[0], b[0])), min(u1, max(a[0], b[0]))
        if lo > hi or a[0] == b[0]: continue
        f = lambda u: a + (b - a) * ((u - a[0]) / (b[0] - a[0]))
        pa, pb = (f(lo), f(hi)) if a[0] < b[0] else (f(hi), f(lo))
        if not out or np.linalg.norm(out[-1] - pa) > 1e-9: out.append(pa)
        out.append(pb)
    return np.asarray(out, float) if len(out) >= 2 else np.zeros((0, 2))


_TESS = None


def _tess_fn():
    """Rust tessellator (rvt_fast, bit-identical to rvt_mesh, 13-41x; falls back to the reference inside the adapter), else the reference function"""
    global _TESS
    if _TESS is None:
        try:
            p = os.path.expanduser('~/src/rvt-core/python')
            if os.path.isdir(p) and p not in sys.path: sys.path.append(p)
            import rvt_fast
            _TESS = rvt_fast.tessellate_geometry
        except Exception:
            import rvt_mesh
            _TESS = rvt_mesh.tessellate_geometry
    return _TESS


_FONTS = {}



def blend_rgb(face, transparency, line):
    """colour of a line seen through a face of the given transparency (percent): truncated, as Revit's PDF prints it"""
    t = transparency / 100.0
    return [int((1 - t) * f + t * c + 1e-6) for f, c in zip(face, line)]


def face_origin(Mi, axes, xp, x0):
    """model patterns on a face not parallel to the view (sloped roof in an elevation) are laid in face coordinates (s, t) = (a1 . (x - x0), a2 . (x - x0)),
    x0 = world origin: its position in the hatch's coordinates (Mi @ (u, v)) from one point xp of the face. Adding the world origin's (u, v) unchanged
    (as for faces parallel to the view) put Residential 2020 A-4 north roof shingles 22 px (150 dpi) down the slope from Revit's"""
    a1, a2 = axes; xp = np.asarray(xp, float); d = xp - np.asarray(x0, float)
    return Mi @ xp[:2] - np.array([float(a1 @ d), float(a2 @ d)])


ARCH_STRUCT_CATS = {-2000011, -2000023, -2000014, -2000032, -2000038, -2000035, -2000120, -2000126, -2000127, -2000100, -2001000, -2000080,
                    -2001100, -2000170, -2000171, -2000340, -2000151, -2001330, -2001320, -2001300, -2000180, -2001180, -2001360,
                    -2000160, -2001370, -2000123, -2000124, -2000125, -2000996}
"""architectural / structural model categories: drawn halftone in Mechanical / Electrical / Plumbing discipline views (Revit 2023 PDF rme_basic E201
'Level 2 - Lighting Plan', Electrical, no overrides, New Construction: walls, doors, curtain walls, casework print 170 grey; fixtures, wires black)"""




def discipline_halftone(v, cid, cats):
    """True when a Mechanical / Electrical / Plumbing discipline plan or section draws category cid (or its parent) halftone"""
    if v.get('discipline') not in _MEP_DISC or v.get('kind') not in ('plan', 'section') or os.environ.get('RVT_MEP_HALFTONE', '0') != '1': return False
    return cid in ARCH_STRUCT_CATS or (cats.get(cid) or {}).get('parent') in ARCH_STRUCT_CATS

def mep_floor_mid_on(v, shaded):
    """RVT_MEP_FLOOR_MID: MEP coarse hidden-line sections, cut floors whose coarse fill is not drawn. Revit 2022 / 2023 PDF rme_basic E301 view 503820
    (5 floors) and S545964 (2 floors) print each such floor's cut outline halftone (170, cut pen) and one black line at the mid-height of its cut region,
    along its length, at twice the cut pen (EMPIRICAL width: 1.0 vs 0.5 mm at 1:50). Not in shaded sections (rme E101 risers, m_surfaces 4: the floors
    are in the shaded image, Revit prints no floor lines)."""
    return os.environ.get('RVT_MEP_FLOOR_MID', '1') == '1' and v.get('kind') == 'section' and not shaded


def mep_floor_mid_segs(loops):
    """one horizontal segment per closed cut loop, at the mid-height of the loop's extent, spanning its x extent (view coordinates)"""
    out = []
    for l in loops:
        P = np.asarray(l, float)[:, :2]; ym = float((P[:, 1].min() + P[:, 1].max()) / 2)
        out.append([[float(P[:, 0].min()), ym], [float(P[:, 0].max()), ym]])
    return out


def halftone_style(st):
    from .style import HALFTONE_MIX
    return dict(st, rgb=[int(round(a + (255 - a) * HALFTONE_MIX)) for a in st['rgb']])


def draft_surfpat_skip_3d(pat, view_kind, year=None):
    """RVT_SURFPAT_3D_DRAFT: a DRAFTING surface pattern is not drawn in a 3D view. '0' skip, '1' draw, 'auto' (default) = skip for files
    from 2022 on (Revit PDF export; 2022 rst_basic S202 iso shows only the shade: ab21 P .908 -> .944 R .946 -> .942, the R loss being
    Revit flat shade 190-199 vs ours 200-210 that our stipple used to cover) and draw for older files (Revit 2020 / 2021 IMAGE export prints
    the stipple: 2020 rst_basic S202 R .855 drawn vs .738 skipped); unknown year: drawn."""
    v = os.environ.get('RVT_SURFPAT_3D_DRAFT', 'auto')
    if v == '1': return False
    if v == 'auto' and not (year is not None and year >= int(os.environ.get('RVT_GTEXT_CELL_MINYEAR', '2022'))): return False
    return pat.get('target', 0) == 0 and view_kind == '3d'


def coarse_no_surfpat(v, ov, viewer_cls=None):
    """RVT_SURFPAT_COARSE (default on): a SECTION shown at COARSE detail prints no material surface patterns
    (2022 rst_basic S202: same wall patterned in a fine section, blank in a coarse one; ab21 S202 P .908 -> .920, 0 sheets down).
    Elevations (viewer = InteriorElevArrow) keep them: 2020 Residential A-4 coarse elevations print the brick pattern (R .953 with, .663 without)."""
    if os.environ.get('RVT_SURFPAT_COARSE', '1') != '1': return False
    if viewer_cls == 'InteriorElevArrow' and os.environ.get('RVT_SURFPAT_COARSE_ELEV', '0') != '1': return False
    return v.get('kind') == 'section' and (ov.get('detail_level') or v.get('detail_level') or 2) == 1


def mep_no_surfpat(v, cid, cats):
    """True when a Mechanical / Electrical / Plumbing discipline SHADED plan or section skips the surface pattern of category cid:
    the architectural / structural categories print as paper with edges only (rule 38, shaded3d._mep_paper). Revit 2023 PDF rme_basic
    E101 'Power Riser - East' draws wall 576044's course lines halftone (grey 170) inside its raster at a 50 mm phase from ours; omitting
    them: E101 P .867 -> .911, R .907 -> .901. RVT_MEP_NOSURFPAT=0 off"""
    if os.environ.get('RVT_MEP_NOSURFPAT', '1') != '1' or os.environ.get('RVT_MEP_SHADE_PAPER', '1') != '1' or v.get('discipline') not in _MEP_DISC: return False
    from . import shaded3d
    if not (shaded3d.is_shaded_section(v) or shaded3d.is_shaded_plan(v)): return False
    try: c = int(cid)
    except Exception: return False
    return c in ARCH_STRUCT_CATS or (cats.get(c) or {}).get('parent') in ARCH_STRUCT_CATS

def _hatch_w(doc, scale):
    """fill-pattern (hatch) line width: Revit draws pattern lines with pen 1 of the model pen table at the view scale (private 1:20/1:50
    sections: 0.18 mm = 0.51 pt for every wall-layer hatch stroke, where pen 1 = 0.18 mm up to 1:50 and 0.1 mm at 1:100); RVT_HATCH_PEN1=0: fixed 0.1 mm"""
    if os.environ.get('RVT_HATCH_PEN1', '1') != '1': return 0.1
    try:
        from .style import pen_mm
        return pen_mm(doc, 1, scale or 100)
    except Exception:
        return 0.1


def datum_cat(ie):
    """category of an element's prims: its own, or for an uncategorised Level / Grid without a type (rst_basic 'Level 1', id 311: cat -1) the
    class category, as Visibility.elements treats it (Revit's 2022 PDF of the column schedule S205 draws that level); RVT_DATUM_NOCAT=0: as stored"""
    c = ie.get('cat')
    if c in (None, -1) and ie.get('cls') in ('Level', 'Grid') and not ie.get('type') and os.environ.get('RVT_DATUM_NOCAT', '1') == '1':
        c = {'Level': -2000240, 'Grid': -2000220}[ie['cls']]
    return c


def mirror_box_shift(q):
    """rich text whose stored frame is mirrored in view coordinates (x cross y < 0: pretagging annotation of a mirrored / flipped instance,
    2024 Snowdon E106 GFCI x9, 2023 rme E201 OS x21): Revit keeps the glyphs readable but its layout box stays on the stored y side, one box
    height from where svg.text (upright frame, box below the origin) puts it, so the origin moves by -box_h along y. RVT_TEXT_MIRROR_BOX=0 off."""
    yv_ = q.get('y'); xv_ = q.get('x')
    if (yv_ is None or xv_ is None or 'rtf' not in q or not q.get('box') or os.environ.get('RVT_TEXT_MIRROR_BOX', '1') != '1'
            or xv_[0] * yv_[1] - xv_[1] * yv_[0] >= -1e-9): return False
    yu_ = np.asarray(yv_, float)[:2] / max(float(np.linalg.norm(yv_)), 1e-12)
    q['origin'] = (np.asarray(q['origin'], float)[:2] - float(q['box'][1]) * yu_).tolist()
    return True

STAIR_TEXT_UP = 0.77      # sketch stair Up / Down text lift over the riser, em (see legacy_stairs_text)


class _ScaledFont:
    """a substitute font whose advances are scaled to the missing font's (measured mean width ratio on typical Revit label strings)"""
    def __init__(self, f, k): self.f, self.k = f, k
    def getlength(self, t): return self.f.getlength(t) * self.k


# Revit font -> (substitute family, weight, width ratio real / substitute) used only when fontconfig has no real match for the name (host without the Microsoft fonts);
# ratios measured against the real files on remote-host (mean over 14 label strings, spread 2-7 %).  Proprietary fonts are installed per user (~/.local/share/fonts), never committed.
_SUBST = {'trebuchet ms': ('Noto Sans', 'regular', 1.068), 'georgia': ('Liberation Serif', 'regular', 1.045), 'arial black': ('DejaVu Sans', 'bold', 1.032),
          'verdana': ('DejaVu Sans', 'regular', 1.013), 'courier new': ('DejaVu Sans Mono', 'regular', 0.6 / 0.602)}      # both monospace: 0.600 / 0.602 em advances


def _font(name, bold, italic=False):
    if name in ('ARchitxt', 'Swis721 Lt BT') and os.environ.get('RVT_ARIAL_NARROW', 'arial') == 'arial': name = 'Arial'      # the Revit reference machines lack these fonts too and print Arial (Snowdon weld-symbol texts: Revit PDF = ArialMT)
    if name == 'Arial Narrow' and os.environ.get('RVT_ARIAL_NARROW', 'arial') == 'arial': name = 'Arial'      # see svg.font_stack
    k = (name, bold) if not italic else (name, bold, True)
    if k not in _FONTS:
        f = None
        try:
            import subprocess
            from PIL import ImageFont
            import shutil
            if shutil.which('fc-match'):
                out = subprocess.run(['fc-match', '-f', '%{file}|%{family}', '%s:%s' % (name, ('bold' if bold else 'regular') if not italic else ('bold:italic' if bold else 'italic'))], capture_output=True, text=True, timeout=5).stdout
                path, fam = out.split('|', 1)
            else:      # Windows / macOS: no fontconfig, look in the system font folders (rvtplat.fonts)
                from . import _plat; _pf = _plat.fonts()
                path, fam = _pf.find(name, bold)
            f = ImageFont.truetype(path, 200)
            sub = _SUBST.get(name.lower())
            if sub and name.lower() not in fam.lower() and os.environ.get('RVT_FONT_SUBST', '1') == '1':      # fontconfig fell back to something else: use the measured substitute
                p2 = subprocess.run(['fc-match', '-f', '%{file}', '%s:%s' % (sub[0], sub[1])], capture_output=True, text=True, timeout=5).stdout if shutil.which('fc-match') else _pf.find(sub[0], sub[1] == 'bold')[0]
                f = _ScaledFont(ImageFont.truetype(p2, 200), sub[2])
        except Exception: f = None
        _FONTS[k] = f
    return _FONTS[k]


def _carry_runs(plain, styled, final):
    """bold / italic runs per line of the (possibly wrapped) final text: per-character styles of the RTF paragraphs are walked in step with the final text
    (wrapping only turns a space into a newline); None when nothing is bold or italic or the texts do not line up"""
    if not styled: return None
    orig = '\n'.join(''.join(t for t, _, _ in ln) for ln in styled)
    if orig != plain and os.environ.get('RVT_RUNS_RSTRIP', '1') == '1':
        # rtf_text drops a paragraph's trailing spaces, rtf_styled keeps them (Snowdon Structural S000 note '...internal origin.) \par':
        # the mismatch made the whole note print regular, so its bold 'Auto - Internal Origin ...' run came out narrower and wrapped differently)
        st2 = []; pl_ = plain.split('\n')
        for k_, ln in enumerate(styled):
            ln = list(ln)
            j_ = ''.join(t for t, _, _ in ln)
            while k_ < len(pl_) and j_ != pl_[k_] and j_.rstrip(' ') == pl_[k_] and ln and ln[-1][0].endswith(' '):
                t_ = ln[-1][0].rstrip(' ')
                if t_: ln[-1] = (t_,) + tuple(ln[-1][1:]); break
                ln.pop()
            st2.append(ln)
        o2 = '\n'.join(''.join(t for t, _, _ in ln) for ln in st2)
        if o2 == plain: styled, orig = st2, o2
    if orig != plain: return None
    st = [(b, i) for ln_i, ln in enumerate(styled) for t, b, i in ln for _ in t]
    # styles aligned to orig characters (newlines between paragraphs get a dummy style)
    chars = []; k = 0
    for ln_i, ln in enumerate(styled):
        for t, b, i in ln:
            for _ in t: chars.append((b, i))
        if ln_i < len(styled) - 1: chars.append((False, False))
    ptr = 0; lines = [[]]
    for c in final:
        if c == '\n':
            if ptr < len(orig) and orig[ptr] == ' ' and os.environ.get('RVT_RUNS_SPACEPARA', '1') == '1':
                # spaces the wrap dropped, then the paragraph break they stood before (Snowdon cover note: an empty paragraph holding one space
                # made the runs give up, so the italic / bold model names printed regular)
                q_ = ptr
                while q_ < len(orig) and orig[q_] == ' ': q_ += 1
                ptr = q_ + 1 if q_ < len(orig) and orig[q_] == '\n' else ptr + 1
            elif ptr < len(orig) and orig[ptr] in ' \n': ptr += 1
            lines.append([]); continue
        if ptr >= len(orig) or orig[ptr] != c: return None
        b, i = chars[ptr]; ptr += 1
        if lines[-1] and lines[-1][-1][1] == b and lines[-1][-1][2] == i: lines[-1][-1] = (lines[-1][-1][0] + c, b, i)
        else: lines[-1].append((c, b, i))
    if not any(b or i for ln in lines for _, b, i in ln): return None
    return lines


def _fitstr(t, sty=None):
    """the line text Revit measures when wrapping: a run of spaces between words counts as one space (2022 / 2023 rst_advanced S-3.0 note
    '150mm  MAX. (TYP)': Revit prints both spaces and keeps 'MAX.' on the first line, 118.8 pt measured as is vs a 116.0 pt wrap width).
    Unchanged with per-character styles (their indices) or RVT_WRAP_MULTISP=0 (old)"""
    if sty is not None or os.environ.get('RVT_WRAP_MULTISP', '1') != '1': return t
    import re as re_
    return re_.sub(r'(?<=\S)  +(?=\S)', ' ', t)


def wrap_text(txt, width, em, name, bold=False, break_words=False, italic=False, char_width=None, styles=None):
    """word-wrap a text note to its width (model feet; em = rendered font size in model feet); measured with the system font of the same name
    (Liberation Sans is metric-compatible with Arial), 0.5 em per character when no font is found. styles: per paragraph a list of per-character
    (bold, italic) from the RTF runs, so a bold run inside a regular note is measured bold (Snowdon cover note '\\b Auto - By Shared
    Coordinates\\b0 ... optional as': Revit wraps before 'as', measured all regular 'as' fitted)"""
    f = _font(name, bold, italic) if italic else _font(name, bold)
    wd0 = (lambda t: f.getlength(t) / 200.0 * em) if f else (lambda t: len(t) * 0.5 * em)
    out = []
    paras = txt.split('\n')
    if styles is not None and (len(styles) != len(paras) or any(len(s_) != len(p_) for s_, p_ in zip(styles, paras))): styles = None
    for pi_, para in enumerate(paras):
        sty = styles[pi_] if styles is not None and any(styles[pi_]) else None
        if sty is not None and f:
            fonts_ = {}
            def wd(t, sty=sty, para=para):
                # t is a prefix-free slice of para (words joined by single spaces): find it at the current line start
                k0 = cur[0]; w_ = 0.0; j = 0
                while j < len(t):
                    st_ = sty[k0 + j] if k0 + j < len(sty) else (False, False); e = j
                    while e < len(t) and (sty[k0 + e] if k0 + e < len(sty) else (False, False)) == st_: e += 1
                    key = (bold or st_[0], italic or st_[1])
                    if key not in fonts_: fonts_[key] = (_font(name, key[0], key[1]) if key[1] else _font(name, key[0])) or f
                    w_ += fonts_[key].getlength(t[j:e]) / 200.0 * em; j = e
                return w_
        else: wd = wd0
        cur = [0]; pos = 0
        line = ''
        # leading spaces of a paragraph are text: Revit measures and prints them (2022 / 2023 rst_basic S204 note '\\fs40  Spread footing
        # (1177820) (F)': with its leading space the line is 263.4 pt > 260.4 pt stored width, so '(F)' wraps). RVT_WRAP_LEADSP=0: dropped (old)
        lead = para[:len(para) - len(para.lstrip(' '))] if os.environ.get('RVT_WRAP_LEADSP', '1') == '1' else ''
        line = lead; pos = len(lead)
        for w in (para[len(lead):] if lead else para).split(' '):
            has = line.strip() != '' if lead else bool(line)
            t = (line + ' ' + w) if has else (line + w)
            if has and wd(_fitstr(t, sty)) > width: out.append(line); line = w; cur[0] = pos
            else: line = t
            pos += len(w) + 1
            cw = char_width or width          # text notes: an over-wide word breaks against the full stored width, words wrap inside the margin
            if break_words and wd(line) > cw * float(os.environ.get("RVT_WRAP_BREAK_RATIO", "1.0")) and (break_words == 'note' or os.environ.get("RVT_WRAP_BREAKWORD", "0") == "1"):      # off by default: splits Snowdon Electrical tag words Revit keeps (F11, SWITCHBOARD) and does not yet match M601 Retu / rn
                # a word wider than the label by itself: Revit breaks it between characters (2022 rme_basic M601 duct tags: Retu / rn)
                if os.environ.get("RVT_WRAP_DBG"): print("WRAPDBG", repr(line), round(wd(line) / width, 3), round(width, 5), name, flush=True)
                while len(line) > 1 and wd(line) > cw:
                    k = len(line) - 1
                    while k > 1 and wd(line[:k]) > cw: k -= 1
                    out.append(line[:k]); line = line[k:]; cur[0] += k
        out.append(line)
    return '\n'.join(out)



def note_wrap_width(width, cls='TextNote', em=None):
    """paper width a text note's words wrap in: the stored m_lineWidth minus c x the printed em, c = 0.19 (RVT_NOTE_WRAP_EM). Bounds from
    Revit PDFs: 2022 rme M601 'Turning Vanes at Elbows' must not fit its 223.5 pt note at 20 pt (c >= 0.168) and 2024 Snowdon HVAC M106
    'Note: Water Heater vent duct shown' must fit its 154.8 pt note at 9.5 pt (c <= 0.209). A proportional k cannot fit both (k <= .985 vs
    >= .987), nor a constant margin. Over-wide words break against the full width (wrap_text char_width; M601 'Retu' / 'rn' allows
    <= 0.057 em). Without em (or RVT_NOTE_WRAP_EM=k) the older k = 0.979 rule (RVT_NOTE_WRAP_K). RVT_NOTE_WRAP_MARGIN=0 wraps at the full
    width (old); labels (TagNote) unchanged."""
    if cls != 'TextNote' or os.environ.get('RVT_NOTE_WRAP_MARGIN', '1') != '1' or not width: return width
    c = os.environ.get('RVT_NOTE_WRAP_EM', '0.19')
    if em and c != 'k': return max(width - float(c) * em, width * 0.5)
    return width * float(os.environ.get('RVT_NOTE_WRAP_K', '0.979'))


def note_breaks_words(cls='TextNote'):
    """a text note word wider than the note's wrap width breaks between characters (2022 rme M601 duct notes 'Return / Air / Flow': Revit prints
    'Retu' / 'rn'); tag labels keep the separate RVT_WRAP_BREAKWORD switch (off: Snowdon E202 labels keep F11 / F12 whole). RVT_NOTE_BREAKWORD=0 off."""
    return cls == 'TextNote' and os.environ.get('RVT_NOTE_BREAKWORD', '1') == '1'

def pot_points(rec):
    """vertices (model feet) of a PathOfTravel's m_curveLoop (straight curves: origin + dir * param)"""
    cl = ob(rec['fields'].get('m_curveLoop')) or {}; pts = []
    for c in cl.get('m_curves') or []:
        o = ob(c) or {}
        org = o.get('m_origin'); dv = o.get('m_dirVec'); ep = o.get('m_endParams')
        if org is None or dv is None or not ep or len(ep) < 2: continue
        a = np.asarray(org, float) + np.asarray(dv, float) * ep[0]; b = np.asarray(org, float) + np.asarray(dv, float) * ep[1]
        if not pts: pts.append(a.tolist())
        pts.append(b.tolist())
    return pts


ANNO_FILTER_CLASSES = ('Section', 'LinearDimString', 'SpotElevation', 'InteriorElev', 'IndependentTag', 'BeamSystemTag', 'SpanDirectionSymbol', 'RoomTag', 'SpaceTag', 'AreaTag')


FRAMEGATE3D_FLAGS = tuple(int(x, 16) for x in os.environ.get('RVT_FRAMEGATE3D_FLAGS', '1088004,1088204,10880e0,9088104').split(','))


def framing_symbolic_3d_hidden(v, cls, cid, flags):
    """wireframe / hidden-line 3D views (m_surfaces 1 / 2) show structural framing and columns by their solids only: the family's stick,
    hidden-face and frame curves (flags 0x1088004 / 0x1088204 / 0x10880e0 / 0x9088104) are not printed (Snowdon 2024 S000 cover, hidden line:
    dashed black beam lines, P .875 -> .950, R .990 -> .988). Shaded 3D keeps them (rst_basic S001 'Structure (Complete)', Realistic: skipping cost
    R .972 -> .925 in that viewport). RVT_FRAMEGATE3D=0 off, RVT_FRAMEGATE3D_FLAGS (hex list) the flag set"""
    return (v.get('kind') == '3d' and cls == 'FamilyInstance' and cid in (-2001320, -2001330) and (flags or 0) in FRAMEGATE3D_FLAGS
            and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') in (1, 2) and os.environ.get('RVT_FRAMEGATE3D', '1') == '1')


def family_lines_below_depth(kind, is_rcp, wf, z):
    """plan (not ceiling plan) family curves wholly below the view depth plane wf (view z, up) are not drawn, even when the instance box reaches
    into the range: rme 2023 E201 '2400mm - 277V' pendants hang 1-2 ft under Level 2 (box top 0.07 ft over the bottom), Revit prints nothing.
    RVT_FAMLINES_BELOW_DEPTH=0: old (drawn)."""
    if kind != 'plan' or is_rcp or wf is None or not -1e8 < wf or os.environ.get('RVT_FAMLINES_BELOW_DEPTH', '1') != '1': return False
    return bool((np.asarray(z, float) < wf - 1e-3).all())


# Structural Framing usage subcategories (Other, Girder, Joist, Purlin, Horizontal / Vertical / Kicker Bracing): they style a member by its
# structural usage at Coarse detail only; at Medium / Fine the member body takes the Structural Framing category's own pens (rst_advanced 2022
# S-1.0 'Typical Column Detail', Fine 1:50: girder bodies in OST_Girder (pen 6 = 1.0 mm) print thin in Revit, 0 mm of 2.83 pt strokes)
FRAMING_USAGE_CATS = (-2001321, -2001322, -2001323, -2001324, -2001325, -2001326, -2001328)


def usage_gs(gs, detail, doc):
    """the graphics style to draw a framing solid / curve with: None (category pens) for a usage subcategory when the detail is not Coarse.
    RVT_FRAMING_USAGE_COARSE=0: old (usage subcategory pens at every detail level)."""
    if gs in (None, -1) or detail == 1 or os.environ.get('RVT_FRAMING_USAGE_COARSE', '1') != '1': return gs
    return None if (doc['gstyles'].get(gs) or {}).get('cat') in FRAMING_USAGE_CATS else gs


class ViewDrawer:
    def _viewer_cls(self, v):
        """class of the view's viewer element (Section / InteriorElevArrow / ...), None when unknown"""
        vid_ = v.get('viewer')
        if vid_ is None: return None
        try:
            c = (self.vis.info.info.get(vid_) or {}).get('cls')
            if c: return c
            r = self.f.rec(vid_)
            return (r or {}).get('cls') or (r or {}).get('class')
        except Exception: return None

    def _file_year(self):
        if not hasattr(self, '_fyear'):
            try:
                from .gcsched import file_year
                self._fyear = file_year(getattr(self.f, 'fn', None)) if getattr(self.f, 'fn', None) else None
            except Exception: self._fyear = None
        return self._fyear

    def __init__(self, dec, doc, vis=None):
        self.dec = dec; self.doc = doc; self.f = dec.f
        self.vis = vis or Visibility(dec, doc)
        self.stats = collections.Counter()
        from .filters import FilterEval
        self.fe = FilterEval(dec, doc)

    def _rvt22(self):
        c = self.__dict__.get('_r22')
        if c is None:
            from .units import is_2022_plus
            c = self._r22 = bool(is_2022_plus(self.f))        # the framing hidden-line gate is a 2022+ writer behaviour (2020 rst basic draws that geometry in every section)
        return c

    def frame(self, v):
        O = np.asarray(v['origin'], float); X = np.asarray(v['right'], float); Y = np.asarray(v['up'], float); Z = np.asarray(v['dir'], float)
        return O, X, Y, Z

    def planes(self, v, O, Z):
        """cut plane depth (w) and far depth in view coordinates; None when absent"""
        kind = v['kind']; crop = v.get('crop') or {}
        if kind == 'plan' and v.get('range'):
            r = v['range']
            wc = r['cut'] - O[2] if Z[2] > 0 else O[2] - r['cut']
            # reflected ceiling plans look up from the cut plane to the view depth (2020 Residential 'attic' RCP: depth unlimited, Revit
            # shows nothing but markers; 'first floor' RCP: cut 7.5, depth 9.0 = the attic level)
            far = r['depth'] if r.get('plan_view_type') == 2 else min(r['depth'], r['bottom'])
            wf = far - O[2] if Z[2] > 0 else O[2] - far
            return wc, wf, Z * (1 if Z[2] > 0 else 1)
        if kind == 'section' and crop.get('basis'):
            pc = getattr(self, '_piece', None)
            B = np.asarray(crop['basis'], float); co = np.asarray(crop['origin'], float); b = crop['bounds']
            near = co + B[2] * b[2][1]; farp = co + B[2] * b[2][0]
            cu = (v.get('cutters') or {}).get('Cutter')
            if cu and cu.get('origin') is not None and os.environ.get('RVT_CUTTER', '1') == '1': near = np.asarray(cu['origin'], float)       # the view's own cut plane
            wc = float((near - O) @ Z)
            if pc: wc = pc[2]
            wf = float((farp - O) @ Z) if (crop.get('active') or [[1, 1]] * 3)[2][0] else -1e9
            return wc, wf, Z
        return None, -1e9, Z

    def _dim_link_hidden(self, eid, vid):
        """a dimension whose reference is a Revit link instance disappears with the link: the view's link display (m_pRvtLinkOverrides.m_invisibleSet) hides the link TYPE
        (Snowdon L1_43_High: the dimensions on link 2 are absent from Revit's PDF, those on the visible 'Arch Core' link stay)"""
        try:
            from .vg.links import view_links, link_instances
            c = self.__dict__.setdefault('_lnk', {})
            if 'inst' not in c: c['inst'] = link_instances(self.f)
            if not c['inst']: return False
            if vid not in c: c[vid] = view_links(self.f, self.f.rec(vid)['fields'])
            vl, li = c[vid], c['inst']
            for w in (self.f.rec(eid)['fields'].get('m_witnessRefs') or []):
                g = ob(wref(w).get('m_geomRef'))
                e = self.f.eid(g.get('m_elemId')) if g else None
                if e in li and (vl.get(li[e]['symbol']) or {}).get('visible') is False: return True
                if e in li and ((g.get('m_foreignElemIdRef') or {}).get('m_id64') in (None, 2 ** 64 - 1, 2 ** 32 - 1)) and os.environ.get('RVT_DIMLINK2', '0') == '1': return True      # the reference names the link instance but no linked element: Revit cannot resolve it (Snowdon '_Working Links' dimensions are absent from its PDFs)
        except Exception: return False
        return False

    CURTAIN_TYPES = ('NewCurtainWallType', 'CurtainWallType', 'NRCurtainWallType')

    def _curtain_walls(self):
        """walls whose type is a curtain-wall type: Revit draws no body for them (their panels and mullions are elements of their own);
        drawing the wall's own solid added a heavy cut outline along every curtain wall (real ceiling plan: 3 walls 70-90 percent extra ink)"""
        if getattr(self, '_cw', None) is None:
            out = set()
            def _recs(c):
                try: return list(self.f.recs(c) or [])
                except Exception: return []
            types = {r['id'] for c in self.CURTAIN_TYPES for r in _recs(c)}
            if types:
                for c in ('SWall', 'ArcWall'):
                    for r in _recs(c):
                        if self.f.eid(r['fields'].get('m_WallAttributesId')) in types: out.add(r['id'])
            self._cw = out
        return self._cw

    FORM_CLASSES = ('ExtrusionElem', 'BlendElem', 'SweepElem', 'RevolutionElem', 'SweptBlendElem')

    def _no_body_solid(self, eid):
        """solids with no visible body in plans / sections (2021 Technical school 'Section Through Main Stair', Revit PDF shows neither):
        a shaft opening is a void (its solid made a cut outline and a cap hiding the stair background), and the form of an in-place MASS
        family ('Main Building' extrusion: its cut cap hid the whole building interior). Loadable mass instances are left alone."""
        i = self.vis.info.info.get(eid) or {}
        if i.get('cls') == 'ShaftOpening': return True
        if i.get('cls') not in self.FORM_CLASSES: return False
        c = self.__dict__.setdefault('_famcat', {})
        try:
            fam = self.f.eid(self.f.rec(eid)['fields'].get('m_famId'))
            if fam not in c:
                fc = self.f.eid((self.f.rec(fam) or {'fields': {}})['fields'].get('m_categoryId')) if fam else None
                c[fam] = fc - 2 ** 32 if fc is not None and fc > 2 ** 31 else fc
            return c[fam] == -2003400
        except Exception: return False

    def draw(self, vid, *a, **k):
        v = self.doc['views'].get(vid) or self.doc['views'].get(str(vid))
        from .compose import crop_rect_uv
        cr = crop_rect_uv(v) if v else None
        if cr is not None:
            from shapely.geometry import box
            m = 0.05 * max(cr[2] - cr[0], cr[3] - cr[1])
            patterns.CLIP = box(cr[0] - m, cr[1] - m, cr[2] + m, cr[3] + m)
        patterns.WORLD_UV = None
        if v and os.environ.get('RVT_PAT_ORIGIN', '1') == '1' and v.get('kind') in ('plan', 'section'):
            O_, X_, Y_, _ = self.frame(v); patterns.WORLD_UV = (float(-O_ @ X_), float(-O_ @ Y_))       # model patterns are anchored at the world origin, not the view origin
        try:
            pieces = self._jog_pieces(v) if v and not getattr(self, '_piece', None) else None
            if pieces: return self._draw_jogged(vid, v, pieces, a, k)
            d = self._draw(vid, *a, **k)
            if os.environ.get('RVT_CURTAIN_BODY', '1') == '1':
                cw_ = self._curtain_walls()
                if cw_: d['prims'] = [p_ for p_ in d['prims'] if p_.get('elem') not in cw_]
            if v and v.get('kind') == 'graphical_column_schedule' and os.environ.get('RVT_GCS_TABLE', '1') == '1':
                from .gcsched import rebuild
                try: d['prims'] = rebuild(d, self.f, v, d['prims'], self)
                except Exception as ex: self.stats['gcs_error'] += 1
            if v and v.get('kind') == 'plan' and os.environ.get('RVT_LINKS', '1') == '1' and not getattr(self, '_in_link', False):
                try:
                    from .vg.linkdraw import link_prims
                    self._in_link = True
                    try: d['prims'] = list(d['prims']) + link_prims(self, vid, v, d)
                    finally: self._in_link = False
                except Exception as ex: self.stats['link_error'] += 1; self.__dict__.setdefault('_link_err', repr(ex))
            return d
        finally: patterns.CLIP = None; patterns.WORLD_UV = None

    def _jog_pieces(self, v):
        """jogged section line (viewer m_frontCut with more than 2 points): [(u0, u1, w)] pieces parallel to the view plane, each with its own cut plane depth w; None for ordinary sections
        and for callouts (they carry their own cutter)"""
        if v.get('kind') != 'section' or v.get('class') != 'DBViewSection' or v.get('cutters') or os.environ.get('RVT_JOG', '1') != '1': return None
        try:
            r = self.f.rec(v['viewer']); fc = r['fields'].get('m_frontCut') if r else None
        except Exception: return None
        if not fc or len(fc) < 3: return None
        O, X, Y, Z = self.frame(v)
        P = [((np.asarray(q, float) - O) @ X, (np.asarray(q, float) - O) @ Z) for q in fc]
        segs = [(min(a[0], b[0]), max(a[0], b[0]), 0.5 * (a[1] + b[1])) for a, b in zip(P, P[1:]) if abs(a[1] - b[1]) < 1e-6 and abs(a[0] - b[0]) > 1e-6]
        if len(segs) < 2: return None
        segs.sort()
        segs[0] = (-1e9, segs[0][1], segs[0][2]); segs[-1] = (segs[-1][0], 1e9, segs[-1][2])
        return segs

    def _draw_jogged(self, vid, v, pieces, a, k):
        """jogged section: every straight piece of the section line cuts at its own plane; draw the view once per piece and keep each drawing's model content within the piece's u range
        (annotations, datums and text are taken once, from the first drawing that has them)"""
        from shapely.geometry import box, LineString
        merged = None; seen = set(); MODEL = ('cut', 'cut_fill', 'projection', 'symbolic', 'symbolic_fill', 'surface_fill', 'underlay', 'room_fill')
        for (u0, u1, w) in pieces:
            self._piece = (u0, u1, w)
            try: d = self._draw(vid, *a, **k)
            finally: self._piece = None
            bx = box(u0, -1e9, u1, 1e9); keep = []
            for p in d['prims']:
                if p.get('layer') in MODEL and p['t'] in ('cut', 'segs', 'line', 'fill'):
                    keep += self._clip_prim_u(p, bx, u0, u1)
                else:
                    key = (p.get('elem'), p['t'], p.get('layer'), p.get('part'), str(p.get('origin') or (p.get('pts') or [None])[0])[:60])
                    if merged is None or key not in seen: seen.add(key); keep.append(p)
            if merged is None: merged = dict(d, prims=keep)
            else:
                merged['prims'] += keep
                for kk, vv in d['stats'].items():
                    if isinstance(vv, (int, float)): merged['stats'][kk] = merged['stats'].get(kk, 0) + vv
        merged['stats']['jog_pieces'] = len(pieces)
        return merged

    @staticmethod
    def _clip_prim_u(p, bx, u0, u1):
        from shapely.geometry import LineString, Polygon
        def clip_line(pts):
            ls = LineString([q[:2] for q in pts])
            c = ls.intersection(bx)
            return [list(g.coords) for g in getattr(c, 'geoms', [c]) if g.geom_type == 'LineString' and not g.is_empty and len(g.coords) > 1]
        try:
            if p['t'] == 'line':
                parts = clip_line(p['pts'])
                return [dict(p, pts=[list(q) for q in part]) for part in parts]
            if p['t'] == 'segs':
                out = []
                for s_ in p['segs']:
                    if u0 <= min(s_[0][0], s_[1][0]) and max(s_[0][0], s_[1][0]) <= u1: out.append(s_)
                    else:
                        for part in clip_line(s_): out.append([list(part[0]), list(part[-1])])
                return [dict(p, segs=out)] if out else []
            if p['t'] in ('cut', 'fill'):
                loops = []
                for l in p.get('loops') or []:
                    if len(l) < 3: continue
                    pg = Polygon([q[:2] for q in l])
                    if not pg.is_valid: pg = pg.buffer(0)
                    c = pg.intersection(bx)
                    for g in getattr(c, 'geoms', [c]):
                        if g.geom_type == 'Polygon' and g.area > 1e-9: loops.append([list(q) for q in g.exterior.coords])
                segs = None
                if p['t'] == 'cut':
                    segs = []
                    for s_ in p.get('segs') or []:
                        if u0 <= min(s_[0][0], s_[1][0]) and max(s_[0][0], s_[1][0]) <= u1: segs.append(s_)
                        else:
                            for part in clip_line(s_): segs.append([list(part[0]), list(part[-1])])
                if not loops and not segs: return []
                q = dict(p, loops=loops)
                if segs is not None: q['segs'] = segs
                return [q]
        except Exception: return [p]
        return [p]

    def _draw(self, vid, px_mm=0.25, max_elems=None, skip_classes=(), skip_cats=()):
        t0 = time.time()
        self._cur_vid = vid; self._rep_region = None; self._rep_ids = set()
        v = self.doc['views'].get(vid) or self.doc['views'].get(str(vid))
        ev = self.vis.effective(v); self._cur_disc = v.get("discipline")
        scale = v.get('scale') or 100
        if v.get('kind') == 'sheet': scale = 1
        self._scale = scale
        O, X, Y, Z = self.frame(v)
        is_rcp = v.get('kind') == 'plan' and (v.get('range') or {}).get('plan_view_type') == 2
        if is_rcp and Z[2] > 0: Z = -Z                                # looking up: depth axis flipped, plan x/y unchanged
        Mv = np.stack([X, Y, Z])                                     # world -> view rows
        self._up_view = Mv @ np.array([0.0, 0.0, 1.0]); self._world_uvw = -O @ Mv.T       # world origin in view coordinates (uvw = (x - O) @ Mv.T)
        self._O_view, self._Mv_view = np.asarray(O, float), np.asarray(Mv, float)
        wc, wf, _ = self.planes(v, O, Z)
        is_section = v['kind'] == 'section' and v.get('class') == 'DBViewSection'
        cut_w = wc
        self._cut_w = cut_w
        ctx = ViewCtx(Z, detail=ev.get('detail_level') or 2, cut_origin=(O + Z * wc) if wc is not None else None, cut_normal=Z if wc is not None else None, kind=v['kind'], scale=scale)
        W = Walker(self.f, ctx)
        from .annot import Annotations
        self.ann = Annotations(self)
        from .annot import Tags
        self.tags = Tags(self)
        from .annot import Markers
        self.markers = Markers(self)
        def _is_anno(e):
            c = self.vis.info.info.get(e, {}).get('cat')
            return CAT_TYPES.get(c) == 'Annotation' or CAT_TYPES.get((self.doc['categories'].get(c) or {}).get('parent')) == 'Annotation'
        W.is_annotation = _is_anno
        W.invisible_gs = {g for g, st in self.doc['gstyles'].items() if st.get('cat') == -2000064 or 'nvisible' in str((self.doc['categories'].get(st.get('cat')) or {}).get('name'))}     # -2000064: invisible lines (unnamed in 2020 Commercial)
        W.is_2d = lambda e: v['kind'] == 'drafting' or _is_anno(e) or self.vis.info.info.get(e, {}).get('cat') == -2002000     # detail items
        res = Resolver(self.doc, ev, scale)
        rcp_under = self.underlay_range(v, O, Z) if is_rcp else None
        elems, self._vis_why = self.vis.elements(vid, explain=True)
        mep_top0_ = mep_top_w(v, O, Z) if os.environ.get('RVT_MEP_FAMLINES_ABOVE', '1') == '1' else None
        self._vis_elems = set(elems)                 # tags of elements that are not in this view are not drawn (rst basic cross section: CHS / foundation tags)
        prims = []; solids = []      # per element: (eid, cat, tris_uvw, gs)
        meshfixed_ = set()
        occ_owner = []; carve_boxes = {}
        topo = []                    # topography surfaces (meshes, no solids): poche in sections
        toposolids = []              # Revit 2024+ toposolids: contour lines in plans
        occluders = []               # bodies that only hide (internal graphics styles), view coordinates
        datum_ids = []
        stair_skip = set()
        if v['kind'] == 'plan' and not is_rcp:
            for eid in elems:
                if self.vis.info.info[eid]['cls'] != 'StairsElement': continue
                try: sy = self.stairs_symbol(eid, v, O, Mv, scale, res)
                except Exception: sy = None; self.stats['stair_symbol_error'] += 1
                if sy is not None:
                    sp_ = sy[0]
                    bb_ = self.vis.info.bbox(eid)
                    if bb_ is not None and v.get('range') and v['range'].get('cut') is not None and bb_[1][2] < v['range']['cut'] - 0.01 and os.environ.get('RVT_STAIROCC', '1') == '1':
                        try:      # a stair wholly below the cut is hidden by the floors above it (Residential site plan: the basement stair is absent from Revit's DXF)
                            occ_ = self._underlay_occluder(v, O, Mv, elems, bb_[1][2] + 0.5)
                            if occ_ is not None and not occ_.is_empty: sp_ = self._subtract_region(sp_, occ_)
                        except Exception: self.stats['stair_occ_error'] += 1
                    prims += sp_; stair_skip |= sy[1]; self.stats['stair_symbols'] += 1
        for k, eid in enumerate(elems):
            if max_elems and k >= max_elems: break
            if eid in stair_skip: continue
            info = self.vis.info.info[eid]
            if info['cls'] in skip_classes or info['cat'] in skip_cats: continue
            if info['cls'] == 'VolumeOfInterest' and os.environ.get('RVT_SCOPEBOX', '1') == '1': self.stats['scope_box_skipped'] += 1; continue      # scope boxes: not in Revit's element lists (Snowdon East / Parking: FP) nor in its DXF
            if info['cls'] in ('Rebar', 'RebarInSystem', 'AreaReinforcement', 'PathReinforcement') and v['kind'] == 'section' and v.get('view_type') == -1 and os.environ.get('RVT_ELEV_REBAR', '0') != '1': self.stats['rebar_in_elevation_skipped'] += 1; continue      # elevations (view type -1): Revit's DXFs of the Snowdon East / West / North / South carry no rebar, sections and plans do
            if info['cls'] in ('Rebar', 'RebarInSystem') and v['kind'] == 'plan' and not is_rcp and v.get('range') and os.environ.get('RVT_REBAR_CUT', '1') == '1' and not self._rebar_plan_visible(eid, v):
                self.stats['rebar_below_cut_skipped'] += 1; continue      # hidden-line plans (m_surfaces != 1) draw a bar set only where it reaches the cut plane or its cells list the view ('View Visibility States'); sets wholly below the cut have no ink (rst basic Foundation 511142 / Level 2 / Ref Beam system, Snowdon L4 / L5 / L1_43_High)
            if info['cls'] == 'JoistSystem': self.stats['joist_system_skipped'] += 1; continue          # the system's boundary / layout sketch (cyan dashes) is not drawn by Revit (rst basic Level 1, Snowdon L2)
            if ev.get('filters') and info['cls'] in ANNO_FILTER_CLASSES and info['cat'] != INVALID:
                # view filters hide annotation elements too (Snowdon L2: 'Views - Sheets' = NOT Family and Type contains '_Working' hides every section marker)
                fcat = info['cat']
                if info['cls'] == 'Section':      # filters see the marked view's category (Sections / Callouts), not the Viewers category of the marker
                    fcat = -2000537 if (self.f.rec(eid) or {}).get('fields', {}).get('m_sectionCreationMethod') == 202 else -2000200
                elif info['cls'] == 'InteriorElev': fcat = -2000535
                if not self.fe.view_filters(ev, eid, fcat, (self.doc['categories'].get(fcat) or {}).get('parent', INVALID))[0]:
                    self.stats['hidden_by_filter'] += 1; continue
            if v['kind'] == 'plan' and (v.get('discipline') == 2 or os.environ.get('RVT_ABOVECUT_ALL', '1') == '1') and info['cat'] == -2001320 and (v.get('range') or {}).get('cut') is not None:
                # structural plans: framing wholly above the cut plane is not drawn (Snowdon L2: beam 640539 z 13.7..18.3 vs cut 10.1, absent in Revit's sheet)
                bb_ = self.vis.info.bbox(eid)
                if bb_ is not None and bb_[0][2] > v['range']['cut'] + 0.01: self.stats['above_cut_hidden'] += 1; continue
            if info['cls'] in ('Grid', 'Level'): datum_ids.append(eid); continue
            if info['cls'] == 'LinearDimString':
                if os.environ.get('RVT_DIMLINK', '1') == '1' and self._dim_link_hidden(eid, vid): self.stats['dim_hidden_link'] += 1; continue      # dimensions to a link instance that this view hides
                try: prims += self.ann.dimension(eid, O, Mv, scale, res); self.stats['dimensions'] += 1
                except Exception as ex: self.stats['dimension_error'] += 1
                continue
            if info['cls'] == 'AngularDim':
                try: prims += self.ann.angular_dimension(eid, O, Mv, scale, res); self.stats['angular_dimensions'] += 1
                except Exception: self.stats['dimension_error'] += 1
                continue
            if info['cls'] == 'ImageInstance' and os.environ.get('RVT_IMAGEINST', '1') == '1':
                try: prims += self.image_instance(eid, O, Mv); self.stats['image_instances'] += 1
                except Exception: self.stats['image_instance_error'] += 1
                continue
            if info['cls'] == 'SpotElevation':
                try:
                    sp = self.ann.spot_slope(eid, O, Mv, scale, res)
                    if sp: self.stats['spot_slopes'] += 1
                    else: sp = self.ann.spot_elevation(eid, O, Mv, scale, res); self.stats['spot_elevations'] += bool(sp)
                    prims += sp
                except Exception: self.stats['spot_error'] += 1
                continue
            if info['cls'] == 'FamilyInstance' and v['kind'] == 'plan' and (ev.get('detail_level') or 2) >= 2:       # family text labels only at medium / fine detail (Residential area plan and attic at coarse detail show none: REF. / DW / W)
                try: prims += self.family_label(eid, O, Mv, scale)
                except Exception as ex_: self.stats['family_label_error'] += 1; self.__dict__.setdefault('_fle', repr(ex_))
            if info['cls'] == 'InteriorElev':
                from .compose import crop_rect_uv as _cru
                cr = _cru(v) if v['kind'] == 'plan' else None
                if cr is not None:
                    pos_ = (self.f.rec(eid, 'InteriorElev') or {}).get('fields', {}).get('m_pos')
                    if pos_ is not None:
                        u_, w_ = ((np.asarray(pos_, float) - O) @ Mv.T)[:2]
                        if not (cr[0] <= u_ <= cr[2] and cr[1] <= w_ <= cr[3]): self.stats['markers_outside_crop'] += 1; continue      # Revit omits elevation markers outside the crop (Commercial Mezzanine)
                try: prims += _hang(self.markers.elevation(eid, O, Mv, scale, res)); self.stats['elevation_markers'] += 1
                except Exception as ex: self.stats['marker_error'] += 1
                continue
            if info['cls'] == 'InteriorElevArrow': continue
            if info['cls'] == 'Stairs' and v['kind'] == 'plan' and not is_rcp and os.environ.get('RVT_LEGACY_STAIR_TEXT', '1') == '1':
                try: prims += self.legacy_stairs_text(eid, v, O, Mv, scale)
                except Exception: self.stats['legacy_stair_text_error'] += 1
            if info['cls'] == 'StairsPathElement':
                try: stl = self.f.eid(self.f.rec(eid, 'StairsPathElement')['fields']['m_stairsLinkElementId']['m_linkInstOrHostId'])
                except Exception: stl = None
                if stl is not None and stl not in elems: self.stats['stair_paths_hidden'] += 1; continue          # the stair itself is not shown in this view (rst basic Level 2): no path
                try: prims += self.stairs_path(eid, v, O, Mv, scale, res, info['cat']); self.stats['stair_paths'] += 1
                except Exception: self.stats['stair_path_error'] += 1
                continue
            if info['cls'] == 'StairsPathElement':
                try: prims += self.stairs_path_text(eid, O, Mv, scale, v)
                except Exception: self.stats['stairs_path_error'] += 1
                continue
            if info['cls'] == 'PathOfTravel' and os.environ.get('RVT_POT', '1') == '1':
                try: prims += self.path_of_travel(eid, O, Mv, res, info['cat'], scale); self.stats['paths_of_travel'] += 1
                except Exception: self.stats['pot_error'] += 1
                continue
            if info['cls'] in ('LineLoad', 'AreaLoad') and os.environ.get('RVT_LINELOAD', '1') == '1':
                try: prims += self.line_load(eid, v, O, Mv, scale, res, info['cat'])
                except Exception: self.stats['line_load_error'] += 1
                continue
            if info['cls'] == 'PropertyLineSegment':
                rg_ = v.get('range') or {}
                if os.environ.get('RVT_PROPLINE_LIST', '1') == '1' and os.environ.get('RVT_PROPLINE_Z', '1') == '1' and not property_line_candidate(
                        v['kind'], rg_.get('plan_view_type'), rg_.get('top'), ((v.get('crop') or {}).get('bounds') or [None, None, [0]])[2][0]):
                    self.stats['property_line_listed_not_drawn'] += 1; continue        # listed by Revit's collector, not drawn in the DXF (visibility.py)
                try: prims += self.property_line(eid, O, Mv, res, v)
                except Exception: self.stats['property_line_error'] += 1
                continue
            if info['cls'] == 'ColorFillLegend':
                try: prims += self.color_legend(eid, v, O, Mv, scale); self.stats['legends'] += 1
                except Exception: self.stats['legend_error'] += 1
                continue
            if info['cls'] == 'Section':
                if -2000200 in self.vis.hidden_categories(self.vis.effective(v))[0] and (self.f.rec(eid) or {}).get('fields', {}).get('m_sectionCreationMethod') != 202:
                    self.stats['section_markers_hidden_cat'] += 1; continue      # Sections category hidden in the view (V/G): Revit draws no section marker (officeC RCP / finishes / interior plans: 71 black markers over-drawn)
                if (self.f.rec(eid) or {}).get('fields', {}).get('m_sectionCreationMethod') == 202:
                    from .annot import callout
                    try: prims += _hang(callout(self, eid, O, Mv, scale, res, vid)); self.stats['callouts'] += 1
                    except Exception: self.stats['marker_error'] += 1
                elif v.get('kind') == 'section':
                    from .annot import section_marker, section_head_extent
                    try:
                        sp_ = self.vis.section_plane_line(eid, v)
                        if sp_:
                            pts_ = sp_[0]
                            from .datums import Datums
                            from .compose import crop_rect_uv as _cru2
                            ar_ = _cru2(v)                              # cut at the crop region (Residential East elevation: the A-2 head sits at the crop top), inset like plan markers
                            if ar_ is not None:
                                i_ = 0.2375 / 12 * scale; top_ = i_
                                he_ = section_head_extent(self, eid) if os.environ.get('RVT_HEADFIT', '1') == '1' else None
                                if he_: top_ = he_ * scale          # the head symbol (circle + stub, 0.0503 ft of paper outward) sits entirely inside the crop: line cut one symbol length below the crop top (Residential East: Revit symbol tip at the crop top)
                                if he_ and ((np.asarray(pts_[0], float) - O) @ Mv.T)[1] <= ar_[3] + 1e-6: top_ = -1e6     # the line's own top lies inside the crop: the head hangs outside it unclamped (rst basic: line ends at the plane top)
                                ar_ = (ar_[0] + i_, ar_[1] + i_, ar_[2] - i_, ar_[3] - top_)
                            if ar_ is not None:                       # the marker line is cut at the annotation crop region (rst basic longitudinal section: S202 line ended 400 px below the view)
                                P_ = np.asarray([((np.asarray(q, float) - O) @ Mv.T)[:2] for q in pts_]); vis_ = []
                                for a_, b_ in zip(P_[:-1], P_[1:]):
                                    sg_ = Datums._clip(a_, b_, ar_)
                                    if sg_ is not None: vis_.append(sg_)
                                if not vis_: continue
                                Q_ = [vis_[0][0]]
                                for a_, b_ in vis_:
                                    if np.linalg.norm(a_ - Q_[-1]) > 1e-6: Q_.append(a_)
                                    Q_.append(b_)
                                pts_ = [np.asarray(O) + np.asarray(Mv.T @ np.array([q[0], q[1], 0.0])) for q in Q_]
                            prims += _hang(section_marker(self, eid, O, Mv, scale, res, vid, pts=pts_)); self.stats['section_markers'] += 1
                    except Exception: self.stats['marker_error'] += 1
                elif v.get('kind') == 'plan':
                    from .annot import section_marker
                    try: prims += _hang(section_marker(self, eid, O, Mv, scale, res, vid)); self.stats['section_markers'] += 1
                    except Exception: self.stats['marker_error'] += 1
                continue
            if info['cls'] in ('IndependentTag', 'BeamSystemTag', 'SpanDirectionSymbol', 'RoomTag', 'SpaceTag', 'AreaTag'):
                try: prims += self.tags.tag(eid, O, Mv, scale, res); self.stats['tags'] += 1
                except Exception as ex: self.stats['tag_error'] += 1
                continue
            if info['cls'] == 'ContourLabelingElem':
                try:
                    from .compose import crop_rect_uv as _cru3
                    prims += self.ann.contour_labels(eid, O, Mv, scale, res, _cru3(v))
                except Exception: self.stats['contour_label_error'] += 1
                continue
            if info['owner'] == vid and (info['cls'] == 'TextNote' or info['cls'] == 'TagNote' and os.environ.get('RVT_FAMLABELS', '1') == '1'):
                # TagNote = a label in a family's own view (.rfa: tag / head / title families): drawn with its sample text, as Revit's family editor does
                tp = self.text_note(eid, O, Mv, scale, cls=info['cls'])
                if tp:
                    prims.append(tp); self.stats['text_notes'] += 1
                    try: prims += self.text_note_leaders(eid, O, Mv, scale, res, info['cat'])
                    except Exception: self.stats['leader_error'] += 1
                continue
            if info['cls'] == 'RoomElem' and v['kind'] == 'plan':
                try: prims += self.room_fill(eid, v, O, Mv, wc)
                except Exception: self.stats['room_fill_error'] += 1
            if info['cls'] == 'CurveElem' and info['cat'] == -2000077:
                try:
                    ip = self.insulation(eid, O, Mv, res)
                    if ip is not None: prims += ip; self.stats['insulation'] += 1; continue
                except Exception: self.stats['insulation_error'] += 1
            if info['cls'] == 'RoomElem' and info['cat'] == -2001024 and v['kind'] == '3d':
                try: prims += self.load_area_outline(eid, O, Mv, res)
                except Exception: self.stats['load_area_3d_error'] += 1
                continue
            if info['cls'] in NO_SOLID_CLASSES: self.stats['spatial_skipped'] += 1; continue     # rooms/spaces/areas: drawn through their sub-categories (interior fill, reference), stage 5
            try: pieces = (self.repeating_detail(eid, W) if info['cls'] == 'CurveElem' and os.environ.get('RVT_REPDETAIL', '1') == '1' else None) or W.walk_record(eid)
            except Exception as ex:
                self.stats['walk_error'] += 1
                if os.environ.get('RVT_DEBUG'): import traceback; traceback.print_exc()
                continue
            cid = info['cat']
            if info['cls'] == 'CurveElem' and pieces.get('fills') and getattr(self, '_rep_ids', None) is not None and eid in self._rep_ids:
                try:      # the area the repeating detail components cover replaces the wall layer's own surface pattern (Commercial parapet bricks)
                    from shapely.geometry import Polygon
                    from shapely.ops import unary_union
                    pg_ = [Polygon([q[:2] for q in ((np.asarray(l, float) - O) @ Mv.T)]).buffer(0) for fl_ in pieces['fills'] for l in fl_.get('loops') or [] if l is not None and len(l) > 2]
                    self._rep_region = unary_union([self._rep_region] + pg_) if getattr(self, '_rep_region', None) is not None else unary_union(pg_)
                except Exception: self.stats['rep_region_error'] += 1
            fvis, fovs = self.fe.view_filters(ev, eid, cid, (self.doc['categories'].get(cid) or {}).get('parent', INVALID)) if ev.get('filters') else (True, [])
            if not fvis: self.stats['hidden_by_filter'] += 1; continue
            st_ = elems.get(eid) if isinstance(elems, dict) else None
            pov = None
            if st_ in PHASE_IDX and self.vis.pfilters.get(ev.get('phase_filter')):
                if self.vis.pfilters[ev['phase_filter']]['presentation'][PHASE_IDX[st_]] == 2:
                    pov = self.doc.get('phase_overrides', {}).get(PHASE_IDX[st_])
            ov = res.overrides(eid, cid, fovs, pov, self.system_override(eid, cid))
            if not (ov or {}).get('halftone') and discipline_halftone(v, cid, self.doc['categories']):
                ov = dict(ov or {}, halftone=True); self.stats['discipline_halftone'] += 1
            if cid == PIPE_FITTING_CAT and mep_top0_ is not None and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_FITTING_RISEDROP', '1') == '1':
                try:
                    for ring_ in self.fitting_rings(eid, O, Mv):
                        prims.append({'t': 'line', 'pts': ring_, 'elem': eid, 'layer': 'projection',
                                      'style': res.line(None, cid, 'proj', eid, ov=dict(ov or {}, proj_weight=int(os.environ.get('RVT_RISEDROP_PEN', '4'))))})
                        self.stats['fitting_risedrop'] += 1
                except Exception: self.stats['fitting_risedrop_error'] += 1
            if info['cls'] == 'RbsWireCurve' and v['kind'] == 'plan' and os.environ.get('RVT_WIRES', '1') == '1':
                try:
                    wp_ = self.wire_prims(eid, O, Mv, res, ov)
                    if wp_: prims += wp_; self.stats['wires'] += 1; continue
                except Exception: self.stats['wire_error'] += 1
            if info['cls'] in ('SiteSurface', 'TopographySurface'): topo.append((eid, cid, ov))
            if info['cls'] == 'Toposolid': toposolids.append((eid, cid, ov))
            anno = CAT_TYPES.get(cid) == 'Annotation' or CAT_TYPES.get((self.doc['categories'].get(cid) or {}).get('parent')) == 'Annotation'
            if anno and info['cls'] == 'FamilyInstance':
                try: prims += self.tags.instance_labels(eid, O, Mv, res, legend=v['kind'] == 'legend')
                except Exception: self.stats['label_error'] += 1
                try:                                                      # leaders of generic annotations / keynote notes: anchor -> elbow -> end (Residential details 4 and 5 of sheet A-2)
                    for lo_ in (self.f.rec(eid)['fields'].get('m_leaders') or []):
                        l_ = ob(lo_); pts_ = [((np.asarray(l_[k_], float) - O) @ Mv.T)[:2] for k_ in ('m_anchor', 'm_elbow', 'm_end') if l_.get(k_)]
                        if len(pts_) == 3:
                            prims.append({'t': 'line', 'pts': [q_.tolist() for q_ in pts_], 'style': res.line(None, cid, 'proj', eid, annotation=True), 'elem': eid, 'layer': 'annotation', 'part': 'leader'})
                            self.stats['annotation_leaders'] += 1
                except Exception: self.stats['leader_error'] += 1
            for tx_ in pieces['texts']:
                q = dict(tx_); q['origin'] = ((np.asarray(q['origin'], float) - O) @ Mv.T)[:2].tolist(); q['layer'] = 'text'
                if q.get('x') is not None:                       # instance transform carries the annotation scale: direction in view coordinates, size x scale (Help Button '?')
                    xv = (Mv @ np.asarray(q['x'], float))[:2]; k_ = float(np.linalg.norm(xv))
                    if k_ > 1e-9:
                        q['x'] = (xv / k_).tolist()
                        if q.get('y') is not None: q['y'] = ((Mv @ np.asarray(q['y'], float))[:2] / k_).tolist()
                        if abs(k_ - 1.0) > 1e-6:
                            q['size'] = (q.get('size') or 0.0078) * k_
                            for kk_ in ('box', 'text_box', 'text_off'):
                                if q.get(kk_): q[kk_] = [a_ * k_ for a_ in q[kk_]]
                        if mirror_box_shift(q): self.stats['text_mirror_box'] += 1
                prims.append(q)
            under_occ = None
            wiregate_ = os.environ.get('RVT_OCC_WIREGATE', '1') == '1'
            wire_ = wiregate_ and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') == 1      # wireframe plans show every line (no occlusion by floors); hidden-line plans hide framing under floors (Snowdon L5 vs L2 / L3: m_surfaces 2 vs 1, hiding the floors in Revit brings L5's joists back)
            if v['kind'] == 'plan' and v.get('range') and info['owner'] == INVALID and not is_rcp:
                rg = v['range']; zlo_ = min(x for x in (rg.get('depth'), rg.get('bottom')) if x is not None); bb_ = self.vis.info.bbox(eid)
                if bb_ is not None and rg.get('top') is not None and bb_[1][2] < zlo_ - 1e-6 and not anno:
                    under_occ = self._underlay_occluder(v, O, Mv, elems, bb_[1][2])
                elif (bb_ is not None and rg.get('top') is not None and not anno and cid == -2001320 and v.get('discipline') != 2 and rg.get('cut') is not None
                      and bb_[1][2] < rg['cut'] - 0.01 and os.environ.get('RVT_FRAME_OCC', '1') == '1' and not wire_ and not (not wiregate_ and os.environ.get('RVT_OCC_BOTTOM', '1') == '1' and rg.get('bottom') is not None and bb_[0][2] <= rg['bottom'] + float(os.environ.get('RVT_OCC_BOT_TOL', '0.2')))):      # beams at / crossing the view range's bottom plane stay visible (Snowdon L2 / L3: recall .35 / .25 -> .86 / .75)
                    under_occ = self._underlay_occluder(v, O, Mv, elems, bb_[1][2])      # framing under a floor in a non-structural plan: the floor hides its symbolic lines (Snowdon L4 / L5: Revit's DXF has none)
            if (cid == -2001320 and v['kind'] == 'plan' and v.get('range') and not is_rcp and not anno and not wire_ and os.environ.get('RVT_FRAME_BELOWBOT', '1') == '1'
                    and (v['range'].get('bottom') is not None and abs(v['range']['bottom']) < 1e8) and self.vis.info.bbox(eid) is not None
                    and self.vis.info.bbox(eid)[1][2] < v['range']['bottom'] - 1e-6 and v['range'].get('top') is not None):
                self.stats['frame_below_bottom_skipped'] += 1; continue      # hidden-line plans: framing wholly below the view range's bottom plane is not drawn (rst basic Roof Level: 40 rafters / purlins at z 20-25 ft under bottom 25.6, 0-4% of their ink in Revit's DXF)
            curves_ = pieces['curves']
            if info['cls'] in ('Rebar', 'RebarInSystem'):
                try: curves_ = self.rebar_bars(eid, curves_) or curves_
                except Exception: self.stats['rebar_error'] += 1
            if cid == -2001320 and info['cls'] == 'FamilyInstance' and v['kind'] == 'plan' and curves_ and os.environ.get('RVT_STICK_CUTBACK', '1') == '1':
                try: curves_ = self._stick_trim(eid, curves_, v, elems)
                except Exception: self.stats['stick_trim_error'] += 1
            if cid == -2001320 and info['cls'] == 'FamilyInstance' and v['kind'] == 'plan' and curves_ and os.environ.get('RVT_BEAM_WIDTH', '1') == '1':
                # framing whose symbolic lines collapsed to ONE line (the family's width is a parameter the saved symbol does not carry: rst basic 'Level Lower' bar joists, 3 coincident lines
                # on the axis): Revit draws the two edges, half the header bbox width either side of the axis (joist 0.16 ft: x 41.79 / 41.95 vs our single 41.9; S-BEAM recall .416)
                try:
                    allq_ = np.concatenate([np.asarray(c_['pts'], float)[:, :2] for c_ in curves_ if c_.get('pts') is not None and len(c_['pts'])])
                    ext_ = allq_.max(0) - allq_.min(0); bb_ = self.vis.info.bbox(eid)
                    if bb_ is not None and float(ext_.max()) > 1.0 and float(ext_.min()) < 0.02:
                        hs_ = sorted(float(t_) for t_ in (bb_[1] - bb_[0])[:2]); w_ = hs_[0]
                        if 0.05 <= w_ <= 3.0 and hs_[1] > 1.0:
                            c0_ = max((c_ for c_ in curves_ if c_.get('pts') is not None and len(c_['pts']) >= 2), key=lambda c_: float(np.ptp(np.asarray(c_['pts'], float)[:, :2], axis=0).max()))
                            a0_, b0_ = np.asarray(c0_['pts'], float)[0], np.asarray(c0_['pts'], float)[-1]; dd_ = (b0_ - a0_)[:2]; dd_ = dd_ / (np.linalg.norm(dd_) or 1.0); nn_ = np.array([-dd_[1], dd_[0], 0.0])
                            curves_ = [dict(c0_, pts=[(a0_ + sg_ * nn_ * w_ / 2).tolist(), (b0_ + sg_ * nn_ * w_ / 2).tolist()]) for sg_ in (1.0, -1.0)]
                            self.stats['beam_width_edges'] += 1
                except Exception: self.stats['beam_width_error'] += 1
            plant_c = None
            if cid == -2001360 and info['cls'] == 'FamilyInstance' and v['kind'] == 'plan' and os.environ.get('RVT_PLANT', '1') == '1':
                try:
                    allp_ = np.concatenate([np.asarray(c_['pts'], float)[:, :2] for c_ in curves_ if c_.get('pts') is not None and len(c_['pts'])])
                    plant_c = ((allp_.min(0) + allp_.max(0)) / 2, float(max(allp_.max(0) - allp_.min(0))) / 2)      # planting symbol centre / radius (world)
                except Exception: plant_c = None
            for c in curves_:
                if 'pts' not in c: continue                  # image placements etc. (drawn by the sheet / title block code)
                if not self.drawable_gs(c.get('gs')): continue
                if self._gs_hidden(ev, c.get('gs')): self.stats['hidden_subcategory_lines'] += 1; continue
                if v['kind'] == 'section' and v.get('view_type') != -1 and (res.gs.get(c.get('gs')) or {}).get('cat') == -2001335 and os.environ.get('RVT_COLLOC', '1') == '1':
                    self.stats['column_location_line_skipped'] += 1; continue      # structural column subcategory -2001335 (thick centre line): not in Revit's DXF of sections (Commercial canopy detail 195606: S-COLS has only the edge pair)
                if v['kind'] == 'plan' and self._elevation_swing(c.get('gs')): self.stats['elevation_swing_skipped'] += 1; continue      # door/window 'Elevation Swing' lines show only in elevations/sections (Residential plan 32: Revit DXF has none)
                if info['cls'] in ('SiteSurface', 'TopographySurface') and v['kind'] in ('section', '3d'): continue   # contour/surface curves are not drawn in elevations (the ground profile comes from the mesh)
                pts = (np.asarray(c['pts'], float) - O) @ Mv.T
                if os.environ.get('RVT_CURVE_DBG') in (str(eid), 'cat%d' % cid): print('CURVE', hex(c.get('flags') or 0), c.get('gs'), (res.gs.get(c.get('gs')) or {}).get('cat'), np.round(pts[[0, -1]], 2).tolist(), file=sys.stderr)
                if plant_c is not None and len(c['pts']) == 2:
                    a_, b_ = np.asarray(c['pts'], float)[:, :2]; ab_ = b_ - a_; L_ = float(np.linalg.norm(ab_))
                    if L_ > 0.5 * plant_c[1]:
                        t_ = float((plant_c[0] - a_) @ ab_) / (L_ * L_)
                        if 0.15 < t_ < 0.85 and float(np.linalg.norm(a_ + ab_ * t_ - plant_c[0])) < 0.05 * plant_c[1] + 0.02:
                            self.stats['planting_diameter_skipped'] += 1; continue      # the symbol's straight lines through its centre (Revit draws the circle and the spokes from the centre, not the diameters)
                if is_section and v['kind'] == 'section' and wf is not None and wf > -1e8 and pts[:, 2].max() < wf - 1e-6: self.stats['curves_beyond_far_clip'] += 1; continue
                if is_section and v['kind'] == 'section' and cut_w is not None and pts[:, 2].min() > cut_w + 1e-6 and not (cid == -2002000 and info['cls'] == 'CurveElem'): self.stats['curves_before_cut'] += 1; continue      # symbol lines wholly in front of the section plane (planting 18 ft before the building section)      # family symbol lines (planting) behind the far clip are not drawn
                if cut_w is not None and not is_section and (pts[:, 2] > cut_w + 1e-6).all() and False: continue
                if cid == -2001300 and v['kind'] == 'plan' and not anno and info['cls'] == 'FamilyInstance' and (c.get('flags') or 0) == 0x1088004 \
                        and os.environ.get('RVT_FND_FLAG1088', '1') == '1':
                    self.stats['foundation_1088_lines_skipped'] += 1; continue      # pile cap family lines flagged 0x1088004 (no 0x200): the cross lines through the piles are not in Revit's plans (rst_advanced S-1.0 'M_Pile Cap-4 Pile')
                if not anno and info['cls'] == 'FamilyInstance' and family_lines_below_depth(v['kind'], is_rcp, wf, pts[:, 2]):
                    self.stats['family_lines_below_depth'] += 1; continue      # family curves wholly below the plan's view depth are not in Revit's plan, even when the instance box reaches into the range (rme 2023 E201: '2400mm - 277V' pendants hang 1-2 ft under Level 2, box top 0.07 ft over the bottom; Revit prints nothing)
                lay = 'symbolic'
                if c.get('frame') and v['kind'] == 'plan' and info['cls'] == 'FamilyInstance' and cid not in (-2001330, -2001320, -2001300) and os.environ.get('RVT_PLAN_FACE_FRAMES', '0') != '1':
                    self.stats['plan_face_frames_skipped'] += 1; continue      # per-direction face outlines of non-structural families: not in Revit's plans (Snowdon Site A101 'Union Station')
                if os.environ.get('RVT_NOFLAG200', '1') == '1' and cid not in (-2001330, -2001320, -2001300) and v['kind'] == 'section' and not anno and info['cls'] == 'FamilyInstance' and (c.get('flags') or 0) == 0x1088004 and len(pts) == 2:
                    self.stats['family_frame_lines'] += 1; continue      # experiment: straight family lines flagged 0x1088004 (no 0x200) in elevations (Commercial Restroom Elevation A: the toilet's 8 frame lines Revit does not draw)
                if v['kind'] == 'plan' and not anno and info['cls'] == 'FamilyInstance' and cid not in (-2001330, -2001320, -2001300) and not (cid == -2001360 and os.environ.get('RVT_PLANT_ABOVE', '1') == '1') and cut_w is not None and (c.get('flags') or 0) & 0x80000 and not (c.get('flags') or 0) & 0x2a0 and (pts[:, 2] > cut_w + 1e-6).all() \
                        and not (mep_top0_ is not None and cid in MEP_ABOVE_CUT_CATS and (pts[:, 2] <= mep_top0_ + 1e-6).all()):
                    self.stats['family_lines_above_cut'] += 1; continue      # (planting is exempt: an RPC tree taller than the cut height still shows its plan ring, Residential attic 9948; RVT_PLANT_ABOVE=0 off) family curves flagged 0x80000 (not 0x20/0x80/0x200) lying above the cut plane (door head / overhead track lines) are not in Revit's plan (Residential 32/36/basement: P +1.4..6 pts, R -0.3..1)
                if cid == -2000014 and v['kind'] == 'section' and info['cls'] == 'FamilyInstance' and (c.get('flags') or 0) == 0x1088004 and os.environ.get('RVT_WIN_SYM', '1') == '1':
                    self.stats['window_elev_symbol_skipped'] += 1; continue      # window family lines flagged 0x1088004 (opening bottom / sides + a vertical centre line) are not in Revit's elevations: the sash edges come from the solids (Residential north: the centre line crosses every double-hung window)
                if is_rcp and not anno and cut_w is not None and (pts[:, 2] > cut_w + 1e-6).all():
                    # family plan symbols below a ceiling plan's cut (furniture, fixtures): only in the underlay, halftone
                    if rcp_under is None: continue
                    zc = -pts[:, 2]
                    if zc.max() < rcp_under[0] - 1e-6 or zc.min() > rcp_under[1] + 1e-6: continue
                    lay = 'underlay'
                # a model family's nested plan annotation (FamilySymbol m_pretaggingGNodes) prints with annotation pens (Revit 2024 PDF Snowdon E010
                # device triangles 0.58 pt; the model pen at 1:384 gave 0.22 pt)
                if not anno: c = dict(c, gs=usage_gs(c.get('gs'), (ov or {}).get('detail_level') or ev.get('detail_level') or 2, self.doc))
                st = res.line(c.get('gs'), cid, 'proj', eid, ov=dict(ov, halftone=True) if lay == 'underlay' else ov, annotation=anno or (bool(c.get('pretag')) and os.environ.get('RVT_PRETAG_PEN', '1') == '1'))
                if under_occ is not None and len(pts) > 1:
                    # plan symbols of elements in the underlay range are hidden by floors/roofs/ceilings between them and the view (looking down)
                    from shapely.geometry import LineString
                    try: diff = LineString(pts[:, :2]).difference(under_occ)
                    except Exception: diff = LineString(pts[:, :2])
                    if diff.is_empty: self.stats['underlay_occluded_lines'] += 1; continue
                    for part in getattr(diff, 'geoms', [diff]):
                        if part.geom_type == 'LineString' and len(part.coords) > 1:
                            prims.append({'t': 'line', 'pts': [list(q) for q in part.coords], 'style': st, 'elem': eid, 'layer': lay})
                    continue
                if not anno and framing_symbolic_3d_hidden(v, info['cls'], cid, c.get('flags')):
                    self.stats['framing_symbolic_3d_skipped'] += 1; continue      # 3D views show framing / columns by their solids only: the family's stick, hidden-face and frame lines (Snowdon 2024 S000 cover: dashed black beam lines Revit does not print)
                if os.environ.get('RVT_FRAMEGATE', '1') == '1' and self._rvt22() and (v['kind'] == 'section' or (v['kind'] == 'plan' and v.get('discipline') != 2)) and cid == -2001320 and (c.get('flags') or 0) in (0x1088004, 0x1088204, 0x10880e0) and ((v.get('display') or {}).get('m_model') or {}).get('m_showHiddenLinesVal') != 2:
                    self.stats['framing_hidden_style_skipped'] += 1; continue      # the family's hidden-line geometry (S-BEAM-HDLN in Revit's DXF) is only drawn when the view shows hidden lines (m_showHiddenLinesVal 2: Snowdon Longitudinal); Cross Section P .837 -> .958
                if v['kind'] == 'plan' and cid == -2000151 and info['cls'] == 'FamilyInstance' and ((c.get('flags') or 0) & 0x1088000) == 0x1088000 and not (c.get('flags') or 0) & 0x8000000 and ((v.get('display') or {}).get('m_model') or {}).get('m_showHiddenLinesVal') != 2: continue      # generic-model families' hidden-line geometry in plans (Snowdon L4 precision .974 -> .998, L2 .959 -> .971, recall -0.2..-0.7)
                pr = {'t': 'line', 'pts': pts[:, :2].tolist(), 'style': st, 'elem': eid, 'layer': lay}
                if v['kind'] == '3d' and not anno and len(pts) > 1: pr['_b'] = np.stack([pts[:-1], pts[1:]], 1)
                if cid == -2001300 and fnd_hidden_dashed(v): pr['_fz'] = pts[:, 2].tolist()      # judged against the foundation buffer after the edges
                if v['kind'] == '3d' and not anno and len(pts) > 1 and info['cls'] in ('Rebar', 'RebarInSystem', 'RebarSystem') and os.environ.get('RVT_REBAR3D_OCC', '1') == '1' and self._rebar3d_occ_year() and not self._rebar_unobscured(eid, v):
                    pr['_w'] = pts; pr['_eps_abs'] = 0.02      # 3D: a bar set is hidden by its concrete unless its cells list the view ('View unobscured'; 2022 rst_basic S001 'Structure (Complete)' 346 sets, none listed)
                if is_section and not anno and len(pts) > 1 and (cid not in UNOBSCURED_CATS or (v.get('view_type') == -1 and os.environ.get('RVT_REBAR_OCC', '1') == '1')):
                    pr['_w'] = pts             # depth-tested below (elevations/sections)
                    if cid in (-2000023, -2000014): pr['_eps'] = 1.5      # doors/windows sit recessed inside the wall thickness
                prims.append(pr)
            for fl in pieces['fills']:
                loops = [((np.asarray(l, float) - O) @ Mv.T)[:, :2].tolist() for l in fl.get('loops') or [] if l]
                if not loops: continue
                pid = fl.get('pattern'); pat = self.doc['fill_patterns'].get(pid) if pid not in (None, -1) else None
                if info['cls'] == 'ImportInstance' and pat is None and os.environ.get('RVT_IMPORT_NOFILL', '1') == '1':
                    # imported CAD (DWG hatches): a fill with no fill pattern (id -1 / none) prints nothing in Revit; we drew it solid black in its
                    # edge style (2021 Technical school A2 'Roofing Termination Detail': two 330 x 40 pt black bands where Revit's PNG has ~8 pct ink)
                    self.stats['import_fill_nopattern'] += 1; continue
                col = fl.get('color')
                if isinstance(col, int) and col >= 1 << 24: col = [0, 0, 0]          # 0x1000000: no explicit colour (black)
                if pat is not None and not pat.get('solid'):
                    reg = patterns.region(loops)
                    if reg is None: continue
                    rot = 0.0
                    pl = fl.get('placer') or {}
                    if pl.get('m_dir') and fl.get('R'):
                        dv = Mv @ (np.asarray(fl['R'], float) @ np.array([pl['m_dir'][0], pl['m_dir'][1], 0.0]))
                        if np.hypot(dv[0], dv[1]) > 1e-9: rot = math.atan2(dv[1], dv[0])
                    prims.append({'t': 'segs', 'segs': patterns.hatch(reg, pat, scale, view_rot=rot), 'style': {'w': _hatch_w(self.doc, scale), 'rgb': col if isinstance(col, list) else [0, 0, 0], 'dash': None},
                                  'elem': eid, 'layer': 'symbolic_fill'})
                elif 'placer' in fl and fl.get('edge_gs') not in (None, -1) and fl['edge_gs'] not in W.invisible_gs and self._region_rgb(fl['edge_gs'], res) not in (None, [255, 255, 255]):
                    # filled region type with a visible line style: its colour is the style's (Commercial 'Help Button' Solid Blue / Solid Black regions)
                    prims.append({'t': 'fill', 'loops': loops, 'color': self._region_rgb(fl['edge_gs'], res), 'pattern': pid, 'gs': fl['edge_gs'], 'elem': eid, 'layer': 'symbolic_fill'})
                elif 'placer' in fl:
                    # solid / pattern-less fill inside a detail or annotation family: a masking region (white) that hides what is drawn
                    # before it in the view's draw order (2020 Residential 'at grade' vs Revit's DXF: lines cut where components overlap)
                    if os.environ.get('RVT_NOMASK') == '1': self.stats['mask_skipped_exp'] += 1; continue
                    if os.environ.get('RVT_DBG_FILL'): print('DBGFILL', eid, pid, repr(fl.get('color')), fl.get('edge_gs'), fl.get('fill_flags'), len(loops), min(len(l) for l in loops), repr(fl.get('placer'))[:120], flush=True)
                    prims.append({'t': 'fill', 'loops': loops, 'color': [255, 255, 255], 'elem': eid, 'layer': 'mask'})
                else:
                    prims.append({'t': 'fill', 'loops': loops, 'color': col if 'placer' in fl else fl.get('color'), 'pattern': pid, 'elem': eid, 'layer': 'symbolic_fill'})
            if info['cls'] == 'FilledRegion' and pieces['solids'] and not pieces['fills'] and os.environ.get('RVT_FAMREGION', '1') == '1':
                # filled / masking region drawn in a family's own view (.rfa drafting / plan views): its saved graphics are a planar
                # solid, not fill pieces, so without this only its outline was drawn (section tails, filled arrows, spot targets)
                try:
                    fp_ = self.family_region_fill(eid, pieces['solids'], O, Mv, scale, res)
                    if fp_: prims += fp_; self.stats['family_region_fill'] += 1
                except Exception: self.stats['family_region_fill_error'] += 1
            for s in pieces['solids']:
                if self._gs_hidden(ev, s.get('gs')): self.stats['hidden_subcategory_solids'] += 1; continue
                if not self.drawable_gs(s.get('gs')):
                    # internal-category bodies (2020 Residential wall bodies, cat -2000896): their edges are not drawn but they hide
                    # what lies behind them (elevations otherwise show every interior object through the walls)
                    self.stats['hidden_internal_solids'] += 1
                    if cid in OCCLUDER_CATS:
                        T = self._tess(s)
                        if T is not None and len(T[0]) <= 2 and cid == -2000011 and OCC_NOPLANE and scale >= 48:
                            # a two-triangle sheet is a wall layer interface plane over the whole wall extent, without the openings of the wall body (Commercial East 29154: it hid the recessed storefront behind the canopy wall)
                            self.stats['planar_occluder_skipped'] += 1; continue
                        if T is not None and len(T[0]): occluders.append((T[0] - O) @ Mv.T); occ_owner.append(eid)
                    continue
                T = self._tess(s)
                if T is None or not len(T[0]): continue
                tris, fid = T[0], T[1]
                if info['cls'] == 'SWall' and os.environ.get('RVT_WALL_MESHFIX', '1') == '1':
                    # wall pieces whose saved graphics are a stray 10 x 10 ft box (vg phases scene: 4 demolished pieces at openings, header bbox 3 x 1.1 ft; only when the solid box is > 8x the header box): the reader's element mesh is right
                    hb_ = self.vis.info.bbox(eid)
                    if hb_ is not None:
                        a_ = np.asarray(tris, float).reshape(-1, 3)
                        vs_, vh_ = float(np.prod(np.maximum(a_.max(0) - a_.min(0), 1e-3))), float(np.prod(np.maximum(np.asarray(hb_[1], float) - np.asarray(hb_[0], float), 1e-3)))
                        if ((a_.min(0)[:2] < hb_[0][:2] - 0.5).any() or (a_.max(0)[:2] > hb_[1][:2] + 0.5).any()) and vs_ > 8.0 * vh_:
                            if eid in meshfixed_: continue
                            try:
                                import rvt_elemmesh as E_
                                tr_ = np.asarray(E_.element_mesh(self.f.g, eid).get('tris') or [], float).reshape(-1, 3, 3)
                                mb_ = tr_.reshape(-1, 3)
                                if len(tr_) and (mb_.min(0)[:2] >= hb_[0][:2] - 0.6).all() and (mb_.max(0)[:2] <= hb_[1][:2] + 0.6).all():       # the mesh must agree with the header box, else the walker solid stays
                                    if os.environ.get('RVT_SOLID_DBG'): print('MESHFIX', eid, 'solid', a_.min(0).round(1).tolist(), a_.max(0).round(1).tolist(), 'header', np.asarray(hb_).round(1).tolist(), 'mesh', tr_.reshape(-1, 3).min(0).round(1).tolist(), tr_.reshape(-1, 3).max(0).round(1).tolist(), file=sys.stderr)
                                    tris, fid = tr_, np.arange(len(tr_)); meshfixed_.add(eid); self.stats['wall_meshfix'] += 1
                            except Exception: self.stats['wall_meshfix_error'] += 1
                if info['cls'] == 'FamilyInstance' and cid in COLMESH_CATS and os.environ.get('RVT_COLMESH', '1') == '1':
                    # architectural columns / posts whose saved solid is only a stub of the header box (Residential deck posts: 0.4 ft of 7.9 ft; height is family-parameter driven): the reader's element mesh has the real post
                    hb_ = self.vis.info.bbox(eid)
                    if hb_ is not None and eid not in meshfixed_:
                        a_ = np.asarray(tris, float).reshape(-1, 3); hz_ = float(hb_[1][2] - hb_[0][2]); sz_ = float(a_[:, 2].max() - a_[:, 2].min())
                        if hz_ > 1.0 and sz_ < hz_ / 4.0:
                            try:
                                import rvt_elemmesh as E_
                                tr_ = np.asarray(E_.element_mesh(self.f.g, eid).get('tris') or [], float).reshape(-1, 3, 3); mb_ = tr_.reshape(-1, 3)
                                if len(tr_) and (mb_.min(0) >= np.asarray(hb_[0], float) - 0.6).all() and (mb_.max(0) <= np.asarray(hb_[1], float) + 0.6).all() and float(mb_[:, 2].max() - mb_[:, 2].min()) > 2.0 * sz_:
                                    tris, fid = tr_, np.arange(len(tr_)); meshfixed_.add(eid); self.stats['column_meshfix'] += 1
                            except Exception: self.stats['column_meshfix_error'] += 1
                uvw = (tris - O) @ Mv.T
                if s.get('cutnode') and cut_w is not None and v['kind'] == 'plan' and os.environ.get('RVT_CUTNODE', '1') == '1':
                    z0_, z1_ = float(uvw[:, :, 2].min()), float(uvw[:, :, 2].max())
                    if not (z0_ <= cut_w <= z1_): uvw[:, :, 2] += cut_w - (z0_ + z1_) / 2      # the family's cut-profile extrusion follows the cut plane (Snowdon steel columns in L4: base-level slab moved to the cut)
                m = self.solid_material(T[2] if len(T) > 2 else None)
                ov2 = dict(ov, _mat=m) if m is not None else ov
                if (v['kind'] in ('section', '3d') or (v['kind'] == 'plan' and ((cid == -2000032 and not is_rcp) or (cid == -2000035 and os.environ.get('RVT_PLAN_ROOFPAT', '0') == '1') or plan_mat_solid(cid, is_rcp)))) and len(T) > 2 and T[2] is not None: ov2 = dict(ov2, _frs=T[2])   # plans: floor top surface pattern (Commercial 'Sand' dots under the room colours)
                solids.append((eid, cid, uvw, fid, usage_gs(s.get('gs'), (ov or {}).get('detail_level') or ev.get('detail_level') or 2, self.doc), ov2))
            if info['cls'] == 'BaseRailing' and v['kind'] in ('section', 'plan') and os.environ.get('RVT_RAILMESH', '1') == '1':
                # railings: the balusters / rails live in symbol instances that the walker leaves without solids; the reader's element mesh has them (Commercial Building Section A-FLOR-HRAL: the mezzanine railing rails)
                try:
                    import rvt_elemmesh as E_
                    m_ = E_.element_mesh(self.f.g, eid); tr_ = np.asarray(m_.get('tris') or [], float).reshape(-1, 3, 3)
                    own_ = sum(len(x[2]) for x in solids if x[0] == eid)
                    if len(tr_) > own_:
                        solids = [x for x in solids if x[0] != eid]      # the mesh carries the rails as well as the posts the walker found
                        gs_ = ((self.doc['categories'].get(cid) or {}).get('proj') or {}).get('gstyle')
                        fid_ = np.asarray(m_.get('fid') if m_.get('fid') is not None and len(m_.get('fid')) == len(tr_) else np.arange(len(tr_)))
                        solids.append((eid, cid, (tr_ - O) @ Mv.T, fid_, gs_, ov)); self.stats['railing_mesh'] += 1
                except Exception: self.stats['railing_mesh_error'] += 1
            if info['cls'] == 'FamilyInstance' and v['kind'] == 'section' and scale >= 24 and os.environ.get('RVT_FAM_MESHFIX', '1') == '1':
                # elevations / sections: a family whose saved solids reach less than 60 % of the element's height (Residential 'wood post' columns: cut-condition geometry variants leave a 0.4 ft top block of an 8 ft post) takes the reader's element mesh
                try:
                    own_ = [x for x in solids if x[0] == eid]
                    hb_ = self.vis.info.bbox(eid)
                    if own_ and hb_ is not None:
                        a_ = np.concatenate([x[2].reshape(-1, 3) for x in own_]); h_ = float(np.asarray(hb_[1], float)[2] - np.asarray(hb_[0], float)[2])
                        import rvt_elemmesh as E_
                        m_ = E_.element_mesh(self.f.g, eid); tr_ = np.asarray(m_.get('tris') or [], float).reshape(-1, 3, 3)
                        hw_ = float(a_[:, 1].max() - a_[:, 1].min()) if len(a_) else 0.0   # view coordinates: u right, v up, w depth
                        if len(tr_) and h_ > 1.0 and hw_ < 0.6 * h_:
                            mb_ = tr_.reshape(-1, 3)
                            if (mb_.min(0) >= np.asarray(hb_[0], float) - 0.6).all() and (mb_.max(0) <= np.asarray(hb_[1], float) + 0.6).all():
                                solids = [x for x in solids if x[0] != eid]
                                solids.append((eid, cid, (tr_ - O) @ Mv.T, np.arange(len(tr_)), own_[0][4], own_[0][5])); self.stats['family_meshfix'] += 1
                except Exception: self.stats['family_meshfix_error'] += 1
        if datum_ids:
            from .datums import Datums
            from .sheet import SheetComposer
            imp = SheetComposer.imperial(type('X', (), {'doc': self.doc, 'IMPERIAL': SheetComposer.IMPERIAL})())
            try: prims += Datums(self).draw(vid, v, datum_ids, O, Mv, scale, res, imp)
            except Exception as ex: self.stats['datum_error'] += 1; print('datum error', repr(ex))
        if v['kind'] in ('plan', 'section') and os.environ.get('RVT_NOVOID_SOLIDS', '1') == '1':
            n_ = len(solids); solids = [x for x in solids if not self._no_body_solid(x[0])]
            if len(solids) < n_: self.stats['void_or_mass_solid_skipped'] += n_ - len(solids)
        self.stats['solids'] += len(solids)
        if not solids and not prims: return {'prims': self._finish(prims, O, Mv), 'stats': dict(self.stats)}
        # depth range clip
        allp = []
        clipped = []
        # underlay (plan views with an underlay level): bodies wholly below the view depth that reach into the underlay range are drawn
        # halftone in projection, hidden only by each other (Revit draws the underlay below the model: the level 2 floor does not hide it)
        under = []
        uw = self.underlay_range(v, O, Z) if v['kind'] == 'plan' else None
        lim = (uw[2] * wc if is_rcp else wf) if uw is not None and wc is not None else None     # main range starts at: plan bottom / RCP cut
        if lim is not None and lim > -1e8:
            rest = []
            for sol in solids:
                z = sol[2][:, :, 2] * uw[2]                           # heights above the view origin
                if z.max() < lim - 1e-3 and z.max() >= uw[0] - 1e-6 and z.min() <= uw[1] + 1e-6:
                    T = sol[2].copy(); T[:, :, 2] = z; under.append((sol[0], sol[1], T) + tuple(sol[3:]))
                else: rest.append(sol)
            solids = rest
            if under: prims += self.underlay(under, uw, px_mm, scale, res)
        if v['kind'] == 'section' and elems:
            try:
                carve_boxes = self._opening_boxes(elems, O, Mv)
                if carve_boxes:
                    occluders = [self._carve_tris(T_, carve_boxes[o_]) if o_ in carve_boxes else T_ for T_, o_ in zip(occluders, occ_owner)]
                    self.stats['carved_hosts'] += len(carve_boxes)
            except Exception: self.stats['carve_error'] += 1
        from .visibility import MEP_DISCIPLINES
        r_ = v.get('range') or {}
        mep_top_w_ = mep_top_w(v, O, Z)
        sbox_ = v.get('section_box') if v['kind'] == '3d' and (v.get('section_box') or {}).get('on') and os.environ.get('RVT_SBOX_CLIP', '1') == '1' else None
        for eid, cid, uvw, fid, gs, ov in solids:
            T = uvw
            idx = np.arange(len(T))
            if cut_w is not None and not (mep_top_w_ is not None and cid in MEP_ABOVE_CUT_CATS):
                keep_full = (T[:, :, 2] <= cut_w + 1e-9).all(1)
                T2 = _clip_tris_halfspace(T, np.array([0, 0, 1.0]), cut_w)
            elif cut_w is not None:
                T2 = _clip_tris_halfspace(T, np.array([0, 0, 1.0]), mep_top_w_)      # MEP plans: ducts / pipes above the cut are drawn up to the view range top (visibility.mep_above_cut)
            else: T2 = T
            if wf is not None and wf > -1e8:
                # plans: floors, stairs and ramps stay visible down to 4 ft below the bottom of the view range (Revit's view range
                # exception; writer test file Plan L2 shows the level 2 floor whose top lies on the view's bottom)
                if not (v['kind'] == 'plan' and not is_rcp and cid in BELOW_RANGE_CATS and T[:, :, 2].max() >= wf - 4.0):
                    T2 = _clip_tris_halfspace(T2, np.array([0, 0, -1.0]), -wf)
            if sbox_ is not None: T2 = _clip_section_box_view(T2, sbox_, O, Mv)
            if len(T2): clipped.append((eid, cid, T2, uvw, fid, gs, ov)); allp.append(T2.reshape(-1, 3))
        if not allp:
            self._load_boundaries_under(prims)
            self._apply_draw_order(v, vid, prims)
            for p in prims: p.pop('_w', None)
            return {'prims': self._finish(prims, O, Mv), 'stats': dict(self.stats)}
        P = np.concatenate(allp)
        px = px_mm / 304.8 * scale                                    # pixel size in model feet
        bx = [P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max()]
        from .compose import crop_rect_uv
        cr = crop_rect_uv(v)
        if cr is not None:      # only the crop region is shown: a whole topography surface in a 1:8 detail made a 64 Mpx coarse buffer (357 s)
            mg = 0.05 * max(cr[2] - cr[0], cr[3] - cr[1]) + 2 * px
            bx = [max(bx[0], cr[0] - mg), max(bx[1], cr[1] - mg), min(bx[2], cr[2] + mg), min(bx[3], cr[3] + mg)]
            if bx[0] >= bx[2] or bx[1] >= bx[3]: bx = [P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max()]
        db = DepthBuffer(bx[0], bx[1], bx[2], bx[3], px)
        # structural plans: floors do not hide framing (rst_basic 2023 S101 Level 1: Revit draws the joists of a joist system under the 0.33 ft
        # slab, as it draws framing symbolic lines there); a second buffer without floors judges framing edges
        dbnf_ = DepthBuffer(bx[0], bx[1], bx[2], bx[3], px) if struct_frame_nofloor(v, is_rcp) else None
        tdb_ = None; tdb_t = 100.0
        noocc_all_ = os.environ.get('RVT_NOOCC') == 'all'; noocc_ = {int(x) for x in os.environ.get('RVT_NOOCC', '').split(',') if x and x != 'all'}
        single_ = v['kind'] == 'plan' and (ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_PIPE_SINGLELINE', '1') == '1'
        cw_occ_ = self._curtain_walls() if os.environ.get('RVT_CURTAIN_BODY', '1') == '1' and os.environ.get('RVT_CURTAIN_NOOCC', '1') == '1' else set()
        for c in clipped:
            if noocc_all_ or c[1] in noocc_: continue
            if single_ and c[1] in (PIPE_CAT, PIPE_FITTING_CAT) and (c[6] or {}).get('detail_level') in (None, 1, 2): self.stats['single_line_not_occluder'] += 1; continue
            if c[1] in (DUCT_CAT, DUCT_FITTING_CAT, FLEX_DUCT_CAT) and v['kind'] in ('plan', 'section', '3d') and ((c[6] or {}).get('detail_level') or ev.get('detail_level') or 2) == 1 \
                    and os.environ.get('RVT_DUCT_SINGLELINE', '1') == '1': self.stats['duct_singleline_not_occluder'] += 1; continue      # single-line pipes / fittings are symbols, not bodies: a riser above a main does not break its line (Snowdon Plumbing P100)
            if os.environ.get('RVT_ONLYOCC') and str(c[1]) not in os.environ['RVT_ONLYOCC'].split(','): continue
            if os.environ.get('RVT_TRANSP_OCC', '1') == '1' and (c[6] or {}).get('transparency'):
                hlr_ = ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') == 2      # hidden-line display
                if v['kind'] == '3d' and c[1] in (-2000032, -2000035, -2000011, -2001300, -2001320, -2001330) and os.environ.get('RVT_TRANSP_FAINT', '1' if hlr_ else '0') == '1':
                    tdb_ = tdb_ if tdb_ is not None else DepthBuffer(bx[0], bx[1], bx[2], bx[3], px); tdb_.add(c[2]); tdb_t = min(tdb_t, float(c[6]['transparency']))      # lines behind a transparent surface stay visible, faintly (Snowdon CoverSheet 3D vs Revit's PNG: floors at 15 % show the joists as light grey zigzag; hidden-line 3D views default on)
                    self.stats['transparent_not_occluder'] += 1; continue
                if not (hlr_ and v['kind'] == '3d' and os.environ.get('RVT_TRANSP_HLR', '1') == '1'):      # 3D only: in plans the rule cost Snowdon L2-L5 / R2 P .001-.002, L5 R .007
                    self.stats['transparent_not_occluder'] += 1; continue      # a surface made transparent by an override does not hide what lies behind it (oracle filters scene A: floor outline under 50 % transparent walls); in hidden-line 3D views it still hides (Snowdon CoverSheet vs Revit PNG)
            if c[1] == -2000011 and c[0] in cw_occ_: self.stats['curtain_wall_not_occluder'] += 1; continue      # curtain wall host sheet: no body in Revit, its panels / mullions hide (2021 Technical school stair section: three curtain walls hid the stairs, railings, furniture beyond)
            if c[1] == -2003500 and v['kind'] == 'section': continue        # stacked-wall parents duplicate their child walls (and cover curtain-wall storefronts): not occluders (Commercial east/south elevation DXF R 0.66/0.69 -> 0.80/0.85)
            self.stats['occluder_cat %s' % c[1]] += 1
            T_ = self._carve_tris(c[2], carve_boxes[c[0]]) if c[0] in carve_boxes else c[2]
            db.add(T_)
            if dbnf_ is not None and c[1] != -2000032: dbnf_.add(T_)
        for T in ([] if os.environ.get('RVT_NOOCC2') else occluders):
            if sbox_ is not None: T = _clip_section_box_view(T, sbox_, O, Mv)
            if cut_w is not None: T = _clip_tris_halfspace(T, np.array([0, 0, 1.0]), cut_w)
            if wf is not None and wf > -1e8: T = _clip_tris_halfspace(T, np.array([0, 0, -1.0]), -wf)
            if len(T):
                db.add(T)
                if dbnf_ is not None: dbnf_.add(T)
        caps = []; cap_eids_ = []
        # cut regions
        if cut_w is not None:
            from . import shaded3d as _sh3_
            _shaded_sect_ = _sh3_.is_shaded_section(v)      # shaded sections draw their cut floors in the shaded image (rme E101 risers, m_surfaces 4): no mid-height line
            for eid, cid, T2, uvw, fid, gs, ov in clipped:
                if cid == -2003500 and v['kind'] in ('section', 'plan') and os.environ.get('RVT_STACKCUT', '0') == '0': continue      # stacked-wall parents duplicate their child walls: their cut outlines are not drawn (Commercial Typ. Parapet precision .688 -> .966, Typ. Wall at Grade .621 -> .804; plans: Level 1 .933 -> .988, plan 36 .757 -> .953, Mezzanine .943 -> .984)
                if cid in (DUCT_CAT, DUCT_FITTING_CAT, FLEX_DUCT_CAT) and v['kind'] in ('plan', 'section') and (ov.get('detail_level') or ev.get('detail_level') or 2) == 1 \
                        and os.environ.get('RVT_DUCT_SINGLELINE', '1') == '1':
                    self.stats['duct_singleline_cut_skipped'] += 1; continue      # coarse ducts are single lines: no cut region (rme_basic E101)
                if cid in (PIPE_CAT, PIPE_FITTING_CAT) and v['kind'] == 'plan' and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 \
                        and os.environ.get('RVT_PIPE_SINGLELINE', '1') == '1' and os.environ.get('RVT_PIPE_SINGLELINE_NOCUT', '1') == '1':
                    # single-line pipes (coarse / medium plans) are drawn as centre lines only: no cut region. A sloped sanitary pipe crossing the
                    # cut plane otherwise prints a long tapered sliver outline (Revit 2024 PDF Snowdon Plumbing P100 L0 sanitary: none)
                    self.stats['pipe_singleline_cut_skipped'] += 1; continue
                segs = _plane_section(uvw, np.array([0, 0, 1.0]), cut_w)
                if not segs: continue
                st = res.line(gs, cid, 'cut', eid, ov=ov)
                loops = self._loops(segs)
                loops2 = [[p[:2] for p in l] for l in loops]
                for l in loops2:
                    # a cut of a solid is closed: an open chain whose ends are close relative to its length lost a face of the mesh (2020
                    # Residential eave detail: wall 206435 without its bottom face) -> close it with a straight edge
                    if len(l) > 3 and not np.allclose(l[0], l[-1], atol=1e-6):
                        Lp = np.asarray(l, float)[:, :2]; per = float(np.linalg.norm(np.diff(Lp, axis=0), axis=1).sum())
                        if np.linalg.norm(Lp[0] - Lp[-1]) < 0.2 * per: l.append(list(l[0]))
                closed2 = [l for l in loops2 if len(l) > 3 and np.allclose(l[0], l[-1], atol=1e-6)]
                if not closed2 and len(loops2) > 1 and scale <= 24 and os.environ.get('RVT_CUTPOLY', '1') == '1':      # detail views only (building sections at 1:96 lose recall: Residential 228085 R .865 -> .858)
                    # a wall solid missing several faces gives open chains that together bound the section (Commercial 'Typ. Wall at Grade' CMU wall: three chains):
                    # polygonize their union into closed faces and take the union of the faces as the cut region
                    try:
                        from shapely.geometry import LineString
                        from shapely.ops import unary_union, polygonize
                        faces = list(polygonize(unary_union([LineString([q[:2] for q in l]) for l in loops2 if len(l) > 1])))
                        if faces:
                            u_ = unary_union(faces); nl = []
                            for pg in getattr(u_, 'geoms', [u_]):
                                if pg.geom_type != 'Polygon' or pg.area < 1e-6: continue
                                nl.append([list(q) for q in pg.exterior.coords]); nl += [[list(q) for q in r_.coords] for r_ in pg.interiors]
                            if nl:
                                keep_segs_ = [(np.array(a_[:2]), np.array(b_[:2])) for l in loops2 for a_, b_ in zip(l, l[1:])]
                                closed2 = loops2 = nl; self.stats['cut_polygonized'] += 1
                                segs = keep_segs_ if os.environ.get('RVT_CUTPOLY') == '2' else [(np.array(a_), np.array(b_)) for l in loops2 for a_, b_ in zip(l, l[1:])]
                    except Exception: self.stats['cut_polygonize_error'] += 1
                if closed2:                     # open fragments next to closed loops come from faces touching the plane: drop them
                    keep_open = _open_cut_fragments([l for l in loops2 if not any(l is c_ for c_ in closed2)], closed2)
                    loops2 = closed2 + keep_open
                    segs = [(np.array(a), np.array(b)) for l in loops2 for a, b in zip(l, l[1:])]
                    if keep_open: self.stats['cut_open_kept'] += len(keep_open)
                if closed2 and cid == -2000011 and eid in carve_boxes and cut_w is not None:
                    # hosted door / window openings are missing in the saved wall solid: take their box out of the cut region where the section plane crosses it
                    try:
                        from shapely.geometry import box as sbox
                        from shapely.ops import unary_union
                        rects = [sbox(lo[0], lo[1], hi[0], hi[1]) for lo, hi in carve_boxes[eid] if lo[2] - 1e-6 <= cut_w <= hi[2] + 1e-6]
                        reg0 = patterns.region(closed2) if rects else None
                        if reg0 is not None:
                            reg1 = reg0.difference(unary_union(rects))
                            if not reg1.equals(reg0):
                                nl = []
                                for pg in getattr(reg1, 'geoms', [reg1]):
                                    if pg.geom_type != 'Polygon' or pg.area < 1e-9: continue
                                    nl.append([list(q) for q in pg.exterior.coords]); nl += [[list(q) for q in r_.coords] for r_ in pg.interiors]
                                if nl:
                                    closed2 = loops2 = nl
                                    segs = [(np.array(a), np.array(b)) for l in loops2 for a, b in zip(l, l[1:])]
                                    self.stats['cut_openings'] += 1
                    except Exception: self.stats['carve_error'] += 1
                if not (os.environ.get('RVT_TRANSP_OCC', '1') == '1' and ov.get('transparency')): caps.append(loops2); cap_eids_.append(eid)       # a transparent cut face hides nothing below it
                prim = {'t': 'cut', 'loops': loops2, 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in segs], 'style': st, 'elem': eid, 'cat': cid, 'layer': 'cut'}
                self._mep_floor_mid = False
                fill = self.cut_fill(eid, cid, gs, ov, ev.get('detail_level') or 2)
                if self._mep_floor_mid and closed2 and mep_floor_mid_on(v, _shaded_sect_):
                    prims.append({'t': 'segs', 'segs': mep_floor_mid_segs(closed2), 'style': dict(st, w=st['w'] * 2), 'elem': eid, 'layer': 'cut_fill', 'pat': 'MEPMID'})
                    st = halftone_style(st); prim['style'] = st
                    self.stats['mep_floor_mid'] += 1
                if fill and ov.get('halftone'):
                    from .style import HALFTONE_MIX
                    fill = dict(fill, color=[int(round(a + (255 - a) * HALFTONE_MIX)) for a in fill['color']])
                cf_i = None
                if fill:
                    reg = patterns.region([l for l in loops2 if len(l) > 3 and np.allclose(l[0], l[-1], atol=1e-6)])
                    pat = self.doc['fill_patterns'].get(fill['pattern'])
                    if reg is not None and pat:
                        if pat.get('solid'): prim['fill'] = fill['color']
                        else: cf_i = len(prims); prims.append({'t': 'segs', 'segs': patterns.hatch(reg, pat, scale), 'style': {'w': _hatch_w(self.doc, scale), 'rgb': fill['color'], 'dash': None}, 'elem': eid, 'layer': 'cut_fill', 'pat': 'C%s' % fill['pattern']})
                if cid in (-2000011, -2000032, -2000035) and closed2 and (ev.get('detail_level') or 2) != 1 and (ov.get('cut_fg_visible') is not False or os.environ.get('RVT_CUTSURF', '1') == '1'):
                    self._wl_done = False
                    try: self.wall_layers(eid, closed2, Mv, scale, res, ov, prims, st, cid)
                    except Exception: self.stats['layer_error'] += 1
                    # RULE (private 1540 sections, 11 walls): a compound host's cut shows only its layers' materials; the whole-body hatch (category material) goes
                    if self._wl_done and os.environ.get('RVT_COMPOUND_CUTFILL', '0') == '1' and ov.get('cut_fg_pattern') is None:
                        if cf_i is not None: prims[cf_i] = dict(prims[cf_i], segs=[]); self.stats['body_hatch_dropped'] += 1
                        prim.pop('fill', None)
                prims.append(prim)
                self.stats['cut_elements'] += 1
        if v['kind'] == 'plan' and os.environ.get('RVT_MATCHLINES', '1') == '1':
            try: self.matchlines(v, O, Mv, res, prims)
            except Exception: self.stats['matchline_error'] += 1
        if topo and v['kind'] == 'plan' and not is_rcp and os.environ.get('RVT_TOPO_OUTLINE', '1') == '1':
            for eid, cid, ov in topo:
                try: self.topo_boundary(eid, cid, ov, O, Mv, res, prims)
                except Exception: self.stats['topo_boundary_error'] += 1
        if cut_w is not None and topo and v["kind"] == "section":
            for eid, cid, ov in topo:
                try:
                    from .compose import crop_rect_uv
                    from . import shaded3d as shaded3d_
                    caps += self.topo_poche(eid, cid, ov, O, Mv, cut_w, scale, res, prims, crop_rect_uv(v), shaded=shaded3d_.is_shaded_section(v))
                except Exception: self.stats['topo_error'] += 1
                if os.environ.get('RVT_TOPO_SIL', '1') == '1':
                    try:                                                      # the ground beyond the plane: its silhouette edges with hidden-line removal (Residential west elevation: Revit draws several ground lines, ours only the profile)
                        import rvt_elemmesh as E_
                        T_ = np.asarray(E_.element_mesh(self.f.g, eid).get('tris') or [], float).reshape(-1, 3, 3)
                        if len(T_):
                            T_ = _clip_tris_halfspace((T_ - O) @ Mv.T, np.array([0, 0, 1.0]), cut_w)
                            if len(T_):
                                Es_ = _silhouette_edges(T_)
                                vis_ = [(a, b) for a, b in db.visible_parts(Es_, px * 2.0) if np.hypot(*(b[:2] - a[:2])) > px * 0.5] if len(Es_) else []
                                if vis_: prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis_], 'style': res.line(None, cid, 'proj', eid, ov=ov), 'elem': eid, 'layer': 'projection'})
                    except Exception: self.stats['topo_silhouette_error'] += 1
        prims = self.merge_cut_outlines(prims)
        if v['kind'] == 'section' and os.environ.get('RVT_WALLWINS', '1') == '1':
            # joined cut regions: where a wall's cut overlaps a floor / foundation sweep, the wall wins (Revit 'Typ. Wall at Grade': the CMU wall runs through the slab and footing
            # without the slab's outline or concrete stipple across it)
            try:
                from shapely.geometry import LineString
                from shapely.ops import unary_union
                inf_ = self.vis.info.info
                wr = [patterns.region([l for l in p_['loops'] if len(l) > 3]) for p_ in prims if p_.get('t') == 'cut' and p_.get('cat') == -2000011 and p_.get('loops')]
                wr = [g for g in wr if g is not None and not g.is_empty]
                if wr:
                    wall_reg = unary_union(wr).buffer(-1e-3)
                    for p_ in prims:
                        if p_.get('layer') not in ('cut', 'cut_fill') or p_.get('t') not in ('cut', 'segs') or not p_.get('segs'): continue
                        if (inf_.get(p_.get('elem')) or {}).get('cat') not in (-2000032, -2001392, -2001263, -2001340): continue
                        ns = []
                        for a_, b_ in p_['segs']:
                            ls = LineString([a_, b_])
                            if not ls.intersects(wall_reg): ns.append([a_, b_]); continue
                            d_ = ls.difference(wall_reg)
                            for g in getattr(d_, 'geoms', [d_]):
                                if g.geom_type == 'LineString' and not g.is_empty and g.length > 1e-6:
                                    c_ = list(g.coords); ns.append([list(c_[0]), list(c_[-1])])
                        p_['segs'] = ns
            except Exception: self.stats['wall_wins_error'] += 1
        wire_ = False
        if os.environ.get('RVT_WIREFRAME', '1') == '1':
            from .vg import display as _disp      # oracle discipline scenes: Wireframe plans show hidden edges, except in the Structural discipline (identical to hidden line)
            surf_ = ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces')
            wire_ = not _disp.drawing_rules(_disp.display_style(surf_), v['kind'], v.get('discipline'))['occlude']
            if wire_: self.stats['wireframe_view'] += 1
        # cut caps (the cut faces at the cut plane) hide what lies below them
        for ci_, loops2 in enumerate([] if wire_ else caps):
            if os.environ.get('RVT_CAPSKIP') and (os.environ['RVT_CAPSKIP'] == 'all' or ci_ in [int(x) for x in os.environ['RVT_CAPSKIP'].split(',')]): continue
            reg = patterns.region([l for l in loops2 if len(l) > 3 and np.allclose(l[0], l[-1], atol=1e-6)])
            if reg is None: continue
            if os.environ.get('RVT_DBGCAPS'): print('CAP', cap_eids_[ci_] if ci_ < len(cap_eids_) else 'topo', [len(l) for l in loops2], np.round(reg.bounds, 1).tolist(), round(reg.area, 1))
            try:
                import mapbox_earcut as earcut
                for poly in getattr(reg, 'geoms', [reg]):
                    rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
                    verts = np.array([q for r in rings for q in r], float)
                    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
                    idx = earcut.triangulate_float64(verts, ends).reshape(-1, 3)
                    T = np.zeros((len(idx), 3, 3)); T[:, :, :2] = verts[idx]; T[:, :, 2] = cut_w
                    db.add(T)
            except Exception as ex: self.stats['cap_error'] += 1
        # projected edges with hidden-line removal
        eps = px * 2.0
        if toposolids and v['kind'] == 'plan' and not is_rcp and os.environ.get('RVT_TOPO_CONTOURS', '1') == '1':
            for eid, cid, ov in toposolids:
                try: self.toposolid_contours(eid, ov, O, Mv, db, eps, res, prims)
                except Exception: self.stats['topo_contour_error'] += 1
        for eid, cid, T2, uvw, fid, gs, ov in clipped:
            E = _feature_edges(T2, None)
            if (cid == -2000126 or (os.environ.get('RVT_ALLSIL', '1') == '1' and cid not in SIL_SKIP)) and v['kind'] == 'section' and os.environ.get('RVT_RAILSIL', '1') == '1':
                # railing rods are smooth cylinders: only their end rings are feature edges; Revit draws the rod silhouettes (long lines: Commercial Building Section A-FLOR-HRAL)
                try:
                    Es = _silhouette_edges(T2) if len(T2) <= 150000 else np.zeros((0, 2, 3))      # pure-python edge map: skip huge single elements
                    if len(Es): E = np.concatenate([E, Es]) if len(E) else Es
                except Exception: self.stats['railing_sil_error'] += 1
            if mep_silhouettes(v['kind'], cid) or struct_silhouettes(v['kind'], cid):
                # 3D too: Revit 2024 PDF Snowdon HVAC M000 cover (orthographic 3D): every round duct / pipe drawn with its two silhouette lines, we drew end rings only
                # round ducts / pipes are faceted cylinders: their only feature edges are the end rings (points in plan); Revit draws the two silhouette
                # lines (Snowdon HVAC L3: 8 in round ducts, every edge projected to a point before)
                try:
                    Es = _silhouette_edges(T2) if len(T2) <= 150000 else np.zeros((0, 2, 3))
                    if len(Es): E = np.concatenate([E, Es]) if len(E) else Es
                except Exception: self.stats['mep_sil_error'] += 1
            rd_ = False
            if cid == PIPE_CAT and v['kind'] == 'plan' and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_PIPE_SINGLELINE', '1') == '1':
                # pipes at coarse / medium detail are single lines: the centre line along the pipe, on top of its own body so the body does not hide it
                # (Revit 2024 PDF Snowdon Plumbing P100, medium detail: one green line per sanitary pipe where we drew both sides)
                cl_ = self.pipe_centerline(eid, T2, Mv)
                if cl_ is not None: E = cl_; rd_ = len(cl_) > 1          # several edges: the rise / drop ring
            elif cid == CONDUIT_CAT and v['kind'] in ('plan', 'section', '3d') and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_CONDUIT_SINGLELINE', '1') == '1':
                # conduits at coarse / medium detail are single lines in every view (Revit 2024 PDF Snowdon Electrical E000 coarse 3D: 530 conduit runs drawn as
                # lines; the body is a smooth cylinder whose only edges are its end rings, so we drew nothing)
                cl_ = self.pipe_centerline(eid, T2, Mv, cls='RbsConduitCurve')
                if cl_ is not None: E = cl_
            elif cid == CONDUIT_FITTING_CAT and v['kind'] in ('plan', 'section', '3d') and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_CONDUIT_SINGLELINE', '1') == '1':
                cl_ = self.fitting_centerline(eid, T2, O, Mv)
                if cl_ is not None: E = cl_
            elif cid in (DUCT_CAT, DUCT_FITTING_CAT, FLEX_DUCT_CAT) and v['kind'] in ('plan', 'section', '3d') and (ov.get('detail_level') or ev.get('detail_level') or 2) == 1 and os.environ.get('RVT_DUCT_SINGLELINE', '1') == '1':
                # ducts and their fittings at coarse detail are single lines (Revit 2020 rme_basic E101 coarse riser sections: the supply duct is
                # one line through the riser, the box we drew is not there)
                cl_ = self.pipe_centerline(eid, T2, Mv, cls='RbsDuctCurve') if cid == DUCT_CAT else self.flex_centerline(eid, T2, O, Mv) if cid == FLEX_DUCT_CAT \
                    else self.fitting_centerline(eid, T2, O, Mv)
                if cl_ is not None: E = cl_; self.stats['duct_singleline'] += 1
            elif cid == PIPE_FITTING_CAT and v['kind'] == 'plan' and (ov.get('detail_level') or ev.get('detail_level') or 2) <= 2 and os.environ.get('RVT_PIPE_SINGLELINE', '1') == '1':
                # fittings of single-line pipes: their centre curves (PipeFittingCenterLine owned by the fitting), so the line runs through elbows / tees
                cl_ = self.fitting_centerline(eid, T2, O, Mv)
                if cl_ is not None: E = cl_
            if cut_w is not None: E = E[~((np.abs(E[:, 0, 2] - cut_w) < 1e-6) & (np.abs(E[:, 1, 2] - cut_w) < 1e-6))]       # edges ON the cut plane belong to the cut outline
            if os.environ.get('RVT_EDGE_DBG') in (str(eid), 'cat%d' % cid): print('EDGES', eid, cid, gs, len(T2), len(E), np.round(T2.reshape(-1, 3).min(0), 2).tolist(), np.round(T2.reshape(-1, 3).max(0), 2).tolist(), file=sys.stderr)       # debug: per-solid edge count before the hidden-line test
            if cid in UNOBSCURED_CATS or (cid == -2001300 and v['kind'] == 'plan' and (v.get('range') or {}).get('bottom') is not None and (self.vis.info.bbox(eid) is not None) and self.vis.info.bbox(eid)[1][2] >= v['range']['bottom'] - 1e-6 and self.vis.info.bbox(eid)[1][2] >= (v['range'].get('cut') or 0) - 12.0):                 # rebar: drawn through its host (Revit 'view unobscured' in the sample views); foundation slabs inside a plan's primary range show through the slab above them (Snowdon Parking pile caps / strip footings)
                vis = [(a, b) for a, b in E if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
                if cid == -2001300 and fnd_hidden_dashed(v):
                    # structural plans showing hidden lines by discipline: the parts of a foundation that something covers (piles under
                    # their cap) are drawn in the hidden style, only what the depth test sees stays solid (Revit 2023 PDF rst_advanced S-1.0
                    # '01 - Entry Level': dashed pile circles inside the caps, 0.28 pt)
                    hst_ = res.line(gs, cid, 'proj', eid, ov=dict(ov or {}, proj_weight=1, proj_pattern=self._hidden_pattern()))
                    if vis: prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': hst_, 'elem': eid, 'layer': 'projection'})
                    # foundations are not occluders of the view buffer: the element's own body (the cap over its piles) decides
                    try:
                        if getattr(self, '_fnd_db_vid', None) is not vid:
                            # all foundation solids of the view (piles are separate nested instances under their cap)
                            self._fnd_db_vid = vid; self._fnd_db = None
                            Us_ = [np.asarray(T_, float).reshape(-1, 3, 3) for e_, c_, T_, *_ in clipped if c_ == -2001300]
                            if Us_:
                                U_ = np.concatenate(Us_); lo_ = U_.reshape(-1, 3).min(0); hi_ = U_.reshape(-1, 3).max(0)
                                self._fnd_db = DepthBuffer(lo_[0] - px, lo_[1] - px, hi_[0] + px, hi_[1] + px, px); self._fnd_db.add(U_)
                        if self._fnd_db is not None: vis = [(a, b) for a, b in self._fnd_db.visible_parts(E, eps) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
                    except Exception: self.stats['foundation_self_hlr_error'] += 1
                    self.stats['foundation_hidden_dashed'] += 1
            elif wire_: vis = [(a, b) for a, b in E if np.hypot(*(b[:2] - a[:2])) > px * 0.5]      # wireframe display: nothing hides an edge
            elif dbnf_ is not None and cid == -2001320: vis = [(a, b) for a, b in dbnf_.visible_parts(E, eps) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
            else: vis = [(a, b) for a, b in db.visible_parts(E, eps) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]      # end-on edges collapse to points
            if os.environ.get('RVT_EDGE_DBG') in (str(eid), 'cat%d' % cid): print('VIS', eid, len(vis), file=sys.stderr)
            if not vis: continue
            st = res.line(gs, cid, 'proj', eid, ov=ov)
            if rd_: st = res.line(gs, cid, 'proj', eid, ov=dict(ov or {}, proj_weight=int(os.environ.get('RVT_RISEDROP_PEN', '4'))))      # Snowdon P100: rings 0.86 pt (pen 4), pipes 1.8 pt (pen 6)
            if tdb_ is not None and not wire_ and cid not in UNOBSCURED_CATS:
                front = [(a, b) for a, b in tdb_.visible_parts(np.asarray(vis, float), eps) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
                if sum(np.hypot(*(b[:2] - a[:2])) for a, b in front) < 0.98 * sum(np.hypot(*(b[:2] - a[:2])) for a, b in vis):
                    al_ = max(min(tdb_t / 100.0, 1.0), 0.05); rgb_ = [int(round(255 - (255 - x_) * al_)) for x_ in list(st.get('rgb') or [0, 0, 0])[:3]]
                    prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': dict(st, rgb=rgb_), 'elem': eid, 'layer': 'projection'})
                    self.stats['transparent_faint'] += 1
                    vis = front
                    if not vis: continue
            prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': st, 'elem': eid, 'layer': 'projection', '_b': np.asarray(vis, float)})
        if getattr(self, '_fnd_db_vid', None) is vid and getattr(self, '_fnd_db', None) is not None:
            # foundation symbolic lines under another foundation (pile centre crosses under the cap): not drawn (rst_advanced S-1.0)
            keep_ = []
            for p_ in prims:
                fz_ = p_.pop('_fz', None)
                if fz_ is None: keep_.append(p_); continue
                P3_ = np.column_stack([np.asarray(p_['pts'], float), np.asarray(fz_, float)])
                segs_ = np.stack([P3_[:-1], P3_[1:]], 1)
                vis_ = [(a, b) for a, b in self._fnd_db.visible_parts(segs_, eps) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
                if not vis_: self.stats['foundation_lines_covered'] += 1; continue
                keep_.append(dict(p_, t='segs', segs=[[a[:2].tolist(), b[:2].tolist()] for a, b in vis_]) if len(vis_) != len(segs_) else p_)
            prims[:] = keep_
        else:
            for p_ in prims: p_.pop('_fz', None)
        # surface patterns of the visible faces (brick, shingles, block...): face material -> Material.surface_pattern, hatched on the
        # projected front-facing triangles, kept where the depth test says the face is visible (sample points of the hatch lines)
        if v['kind'] in ('section', '3d', 'plan') and scale <= 200:
            try:
                # MEP-discipline shaded plans / sections: architectural / structural surface patterns skipped (mep_no_surfpat)
                cats_ = self.doc['categories']
                vcls_ = self._viewer_cls(v)
                for eid, cid, T2, uvw, fid, gs, ov in clipped:
                    if mep_no_surfpat(v, cid, cats_): self.stats['mep_nosurfpat'] += 1; continue
                    # RVT_SURFPAT_COARSE=1: a section at COARSE detail prints no material surface patterns (2022 rst_basic S202: wall 1141833
                    # 'Sand - Dense' printed in Wall section 1199134 (fine), blank in Wall2 1373835 (coarse); dropping it there P .902 -> .914, R =)
                    if coarse_no_surfpat(v, ov, vcls_):
                        self.stats['coarse_nosurfpat'] += 1; continue
                    self._view_kind = v['kind']
                    if ov.get('_frs') is not None: self.surface_hatch(eid, cid, uvw, ov['_frs'], db, eps, scale, prims, ov)
            except Exception:
                self.stats['surface_error'] += 1
                if os.environ.get('RVT_DBG_SURF'): import traceback; traceback.print_exc()
        if (v['kind'] in ('section', '3d') or (v['kind'] == 'plan' and not is_rcp and os.environ.get('RVT_PLAN_MAT_SOLID', '1') == '1')) and os.environ.get('RVT_SOLID_FILL', '1') == '1':
            try:                                                        # solid surface fills of view / filter overrides (Snowdon 'Structure Only': columns by level, framing by z offset): flat colour on the visible front faces, under the linework
                groups = []; groups_nf = []
                for eid, cid, T2, uvw, fid, gs, ov in clipped:
                    if v['kind'] == 'plan' and not plan_mat_solid(cid, is_rcp): continue      # plans: structural members only (rst_basic S101 girders, maroon 'Metal - Steel'); other categories unverified
                    pat_ = self.doc['fill_patterns'].get(ov.get('surf_fg_pattern')) if ov.get('surf_fg_pattern') not in (None, -1) else None
                    if ov.get('surf_fg_visible') is False: continue
                    if (not pat_ or not pat_.get('solid') or not isinstance(ov.get('surf_fg_color'), list)) and ov.get('surf_fg_pattern') in (None, -1) and ov.get('_frs') is not None and os.environ.get('RVT_MAT_SOLID', '1') == '1':
                        # no override: the face material's own surface pattern when it is a solid fill (rst_basic 'Metal - Steel': solid maroon 128,64,64 on every steel column / beam in sections and elevations)
                        mats_ = self.materials(); n_ = np.cross(uvw[:, 1] - uvw[:, 0], uvw[:, 2] - uvw[:, 0]); bycol_ = collections.defaultdict(list)
                        for i_ in np.nonzero(n_[:, 2] > 1e-9)[0]:
                            try: mid_ = int(ov['_frs'][i_])
                            except Exception: continue
                            sp_ = (mats_.get(mid_) or {}).get('surface_pattern') or {}
                            pm_ = self.doc['fill_patterns'].get(sp_.get('id')) if sp_.get('id') is not None else None
                            if pm_ and pm_.get('solid') and isinstance(sp_.get('color'), list): bycol_[tuple(sp_['color'][:3])].append(i_)
                        for col_, ix_ in bycol_.items(): (groups_nf if (dbnf_ is not None and cid == -2001320) else groups).append((uvw[ix_], list(col_) + [int(round(255 * (1 - (ov.get('transparency') or 0) / 100.0)))]))
                        continue
                    if not pat_ or not pat_.get('solid') or not isinstance(ov.get('surf_fg_color'), list): continue
                    n_ = np.cross(uvw[:, 1] - uvw[:, 0], uvw[:, 2] - uvw[:, 0]); fr_ = uvw[n_[:, 2] > 1e-9]
                    if len(fr_): groups.append((fr_, list(ov['surf_fg_color'])[:3] + [int(round(255 * (1 - (ov.get('transparency') or 0) / 100.0)))]))
                gots_ = [db.paint(groups, eps * 1.5) if groups else None, dbnf_.paint(groups_nf, eps * 1.5) if groups_nf else None]
                for got in gots_:
                  if got:
                    import base64
                    a_, b_, c_, d_ = got[1]
                    prims.append({'t': 'image', 'uri': 'data:image/png;base64,' + base64.b64encode(got[0]).decode(), 'center': [(a_ + c_) / 2, (b_ + d_) / 2], 'w': c_ - a_, 'h': d_ - b_, 'angle': 0.0, 'elem': None, 'layer': 'surface_fill'})
                    self.stats['solid_fill_elems'] = len(groups)
            except Exception: self.stats['solid_fill_error'] += 1
        if v['kind'] == '3d' and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') in (3, 4, 5, 6, 7) and os.environ.get('RVT_TRANSP_BLEND', '1') == '1':
            try: prims = self._blend_behind(prims, clipped, bx, px, eps)
            except Exception: self.stats['transp_blend_error'] += 1
        for p_ in prims: p_.pop('_b', None)
        self._load_boundaries_under(prims)
        self._apply_draw_order(v, vid, prims)
        # family symbolic lines in sections/elevations (door swings, window and furniture elevation symbols) are hidden by what is in
        # front of them like model edges (2020 Residential elevations showed every interior door through the walls); tolerance 3"
        eps_s = max(eps, 0.25)
        out = []
        for p in prims:
            P = p.pop('_w', None)
            if P is None: out.append(p); continue
            E = np.stack([P[:-1], P[1:]], 1)
            ea = p.pop('_eps_abs', None)
            vis = [(a, b) for a, b in db.visible_parts(E, ea if ea is not None else max(eps_s, p.pop('_eps', 0.0))) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
            if vis: out.append(dict(p, t='segs', segs=[[a[:2].tolist(), b[:2].tolist()] for a, b in vis], pts=None))
        prims = out
        if v['kind'] == 'plan' and os.environ.get('RVT_SHADED_PLAN', '1') == '1':
            try: prims = self._shade_plan(prims, clipped, v)
            except Exception: self.stats['shade_plan_error'] += 1
        for k_, v_ in gfx.UNKNOWN_CLASSES.items(): self.stats['unknown_gnode ' + k_] = v_
        self.stats['seconds'] = round(time.time() - t0, 1)
        return {'prims': self._finish(prims, O, Mv), 'stats': dict(self.stats), 'conds_unknown': {str(k): v for k, v in W.unknown_conds.items()}}

    def _blend_behind(self, prims, clipped, bx, px, eps):
        """shaded 3D views: a line behind a surface made transparent by an override (t percent) is drawn through it, blended with the surface's
        material colour: (1 - t) x colour + t x line, truncated. rst_basic 2022 S203 'Central Pile - 3D': override 40, material (183, 187, 185):
        Revit's PDF prints the rebar (109, 112, 111). Each line is blended with ONE covering surface colour (stacked surfaces: not modelled)."""
        mats = self.materials(); bufs = {}
        for eid, cid, T2, uvw, fid, gs, ov in clipped:
            t = (ov or {}).get('transparency'); fr = (ov or {}).get('_frs')
            if not t or fr is None: continue
            cnt = collections.Counter(int(m) for m in fr if m is not None and int(m) in mats)
            if not cnt: continue
            col = (mats[cnt.most_common(1)[0][0]] or {}).get('color')
            if not col: continue
            key = (tuple(col[:3]), float(t))
            if key not in bufs: bufs[key] = DepthBuffer(bx[0], bx[1], bx[2], bx[3], px)
            bufs[key].add(uvw)
        if not bufs: return prims
        out = []
        for p in prims:
            rest = p.pop('_b', None)
            if rest is None or not len(rest) or p.get('layer') not in ('symbolic', 'projection'): out.append(p); continue
            L0 = np.linalg.norm(rest[:, 1, :2] - rest[:, 0, :2], axis=1).sum(); back = []
            for (col, t), db_ in bufs.items():
                if not len(rest): break
                front = [(a, b) for a, b in db_.visible_parts(rest, eps)]; Lf = sum(np.hypot(*(b[:2] - a[:2])) for a, b in front)
                if Lf > 0.98 * np.linalg.norm(rest[:, 1, :2] - rest[:, 0, :2], axis=1).sum(): continue
                back.append((rest, blend_rgb(col, t, (p.get('style') or {}).get('rgb') or [0, 0, 0])))
                rest = np.asarray(front, float).reshape(-1, 2, 3)
            if not back or L0 <= 0: out.append(p); continue
            q = {k_: x_ for k_, x_ in p.items() if k_ not in ('pts', 'segs')}; q['t'] = 'segs'
            for sg, rgb in back: out.append(dict(q, segs=[[a[:2].tolist(), b[:2].tolist()] for a, b in sg], style=dict(p['style'], rgb=rgb)))
            if len(rest): out.append(dict(q, segs=[[a[:2].tolist(), b[:2].tolist()] for a, b in rest], style=p['style']))
            self.stats['transp_blend'] += 1
        return out

    def image_instance(self, eid, O, Mv):
        """raster image placed in a view (ImageInstance m_pImageInfo: symbol, transform origin, width / height scale) -> image prim in view coordinates (model feet)"""
        r = self.f.rec(eid, 'ImageInstance'); ii = ob_(r['fields'].get('m_pImageInfo')) or {}
        t = ii.get('m_Trf') or {}
        from .sheet import SheetComposer
        if not hasattr(self, '_sc_img'): self._sc_img = SheetComposer(self.dec, self.doc)
        im = self._sc_img.image(self.f.eid(ii.get('m_symbolId')))
        if not im: return []
        sx, sy = ii.get('m_dWidthScale') or 1.0, ii.get('m_dHeightScale') or 1.0
        o = ((np.asarray(t.get('m_or') or [0, 0, 0], float) - O) @ Mv.T)[:2]
        return [{'t': 'image', 'uri': im[0], 'center': [float(o[0]), float(o[1])], 'w': im[1] * sx, 'h': im[2] * sy, 'angle': 0.0, 'elem': eid, 'layer': 'symbolic_fill'}]

    def _apply_draw_order(self, v, vid, prims):
        dord = v.get('draw_order') or []
        unlisted = -1
        if not dord:
            # no draw order stored (every 2020 Commercial view): view-specific elements still paint over the model in creation (id) order,
            # so their masking regions hide model lines (parapet detail: wall/insulation below the break line); other elements stay model
            owned = sorted({p.get('elem') for p in prims if p.get('elem') is not None and self.vis.info.info.get(p.get('elem'), {}).get('owner') == vid})
            if any(p.get('layer') == 'mask' and p.get('elem') in set(owned) for p in prims): dord = owned; unlisted = -2
        if dord:
            rank = {e: i for i, e in enumerate(dord)}; top = len(dord)
            unl_top = os.environ.get('RVT_UNLISTED_TOP', '1') == '1' and unlisted == -1
            own_ = {e for e in {p.get('elem') for p in prims} if e is not None and self.vis.info.info.get(e, {}).get('owner') == vid} if unl_top else set()
            for p in prims:
                if p.get('layer') in ('cut', 'cut_fill', 'projection'): continue        # model content stays below detail items
                p['order'] = rank.get(p.get('elem'), top if p.get('layer') in ('text', 'annotation', 'annotation_fill', 'datum') else unlisted)
                if p['order'] == unlisted and unl_top and p.get('elem') in own_: p['order'] = top - 0.5      # a view-owned element missing from the stored order was created later: Snowdon 916437 break lines (ids 917465 / 917564) mask the beam

    def _shade_plan(self, prims, clipped, v):
        """shaded display model (m_surfaces 3) in a plan: Revit paints the visible faces flat grey (134) and draws no model edges (m_edges 0): floors and cut faces become fills,
        model projection / cut outlines are dropped (oracle discipline scene 'Architectural Shading', PNG)"""
        surf = ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces')
        if surf not in (3, 7) or v.get('discipline') == 2: return prims
        flat = surf == 7        # consistent colours: unlit material colour, edges stay (oracle PNG 'Architectural FlatColors': grey 128 fills + hidden-line edges)
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        mats_ = self.materials()
        def shade(ov):          # Revit lights the material's shading colour: oracle seed materials 128 / 127 -> 134 / 134 in the PNG
            c = (mats_.get((ov or {}).get('_mat')) or {}).get('color')
            k = 1.0 if flat else 134 / 128.0
            return [min(255, int(round(x * k))) for x in c[:3]] if c and len(c) >= 3 else ([128, 128, 128] if flat else [134, 134, 134])
        fills = []; groups = collections.defaultdict(list)
        for eid, cid, T2, uvw, fid, gs, ov in clipped:
            if cid != -2000032: continue
            col = tuple(shade(ov))
            for t in T2[:, :, :2]:
                pg = Polygon(t)
                if pg.is_valid and pg.area > 1e-9: groups[col].append(pg)
        for col, polys in groups.items():
            u = unary_union(polys).buffer(0)
            for pg in getattr(u, 'geoms', [u]):
                if pg.geom_type == 'Polygon': fills.append({'t': 'fill', 'loops': [[list(q) for q in pg.exterior.coords]] + [[list(q) for q in r.coords] for r in pg.interiors], 'color': list(col), 'elem': None, 'layer': 'surface_fill'})
        ovm = {}
        for eid, cid, T2, uvw, fid, gs, ov in clipped: ovm.setdefault(eid, ov)
        out = []
        if flat:
            for p in prims:
                if p.get('t') == 'cut': fills.append({'t': 'fill', 'loops': p['loops'], 'color': shade(ovm.get(p.get('elem'))), 'elem': p.get('elem'), 'layer': 'cut_fill'})
            self.stats['consistent_plan'] += 1
            return fills + prims
        for p in prims:
            if p.get('layer') == 'projection': self.stats['shaded_edges_dropped'] += 1; continue
            if p.get('t') == 'cut':
                out.append({'t': 'fill', 'loops': p['loops'], 'color': shade(ovm.get(p.get('elem'))), 'elem': p.get('elem'), 'layer': 'cut_fill'}); continue
            if p.get('layer') == 'cut_fill' and p.get('t') == 'segs': continue
            out.append(p)
        self.stats['shaded_plan'] += 1
        return fills + out

    def insulation(self, eid, O, Mv, res):
        """batt insulation (CurveElem, 'Insulation Batting Lines', m_data.m_oUserData: m_width W, m_scale = bulge ratio): Revit's export
        (2020 Residential 'typ. wall' DXF splines) = one chain of cubic S-curves zigzagging between the lines +-W/(2 ratio), step q = W/4 along
        the curve, joined on each side by half loops spanning 2q that reach +-W/2. Straight curves only (None otherwise)."""
        fl = self.f.rec(eid)['fields']
        ud = ((fl.get('m_data') or {}).get('m_oUserData') or {}).get('obj') or {}
        W = ud.get('m_width'); ratio = ud.get('m_scale') or 2.0
        c = ((fl.get('m_pCurveDriver') or {}).get('obj') or {}).get('m_pCrv') or {}
        if not W or self.f.tagname(c.get('ptr')) != 'GLine': return None
        o = c['obj']; t0, t1 = o['m_endParams']
        A = (np.asarray(o['m_origin'], float) + np.asarray(o['m_dirVec'], float) * t0 - O) @ Mv.T
        Bp = (np.asarray(o['m_origin'], float) + np.asarray(o['m_dirVec'], float) * t1 - O) @ Mv.T
        d = (Bp - A)[:2]; L = float(np.linalg.norm(d))
        if L < 1e-9: return None
        d /= L; n = np.array([-d[1], d[0]])
        if ud.get('m_mirrored'): n = -n
        q = W / 4; D = W / ratio                 # step along, span of the zigzag across (2020 Residential: W 5.5", ratio 1.5)
        k = max(2, int(round(L / q))); q = L / k
        sL = -D / 2; sR = D / 2                  # zigzag between these lines; scallops join every second point on each side, bulging outwards
        P = lambda t, s_: (A[:2] + d * t + n * s_).tolist()
        def bez(c, m=10):
            u = np.linspace(0, 1, m)[:, None]; c = np.asarray(c, float)
            return ((1 - u) ** 3 * c[0] + 3 * (1 - u) ** 2 * u * c[1] + 3 * (1 - u) * u ** 2 * c[2] + u ** 3 * c[3]).tolist()
        def bsp(c, m=16):                        # clamped cubic B-spline, 5 control points, knots 0 0 0 0 1 2 2 2 2
            from scipy.interpolate import BSpline
            return BSpline(np.array([0, 0, 0, 0, 1, 2, 2, 2, 2.0]), np.asarray(c, float), 3)(np.linspace(0, 2, m)).tolist()
        loc = lambda pts: [P(t, s_) for t, s_ in pts]
        # phase: the pattern starts on the -n side at the lower end of the curve (2020 Residential wall run downwards: its end; 2020
        # Commercial parapet runs upwards: its start; both vs Revit's DXF splines); horizontal runs: the left end (?)
        lower_end = (Bp[1] < A[1] - 1e-9) or (abs(Bp[1] - A[1]) <= 1e-9 and Bp[0] < A[0])
        ph = k if lower_end else 0
        curves = []
        # points: cusp side at t = L - 2jq, scallop side at t = L - q - 2jq (anchored at the curve end as in Revit's export)
        for i in range(k):                       # segment between t_i = i q and t_i+1
            ta, tb = i * q, (i + 1) * q
            a_cusp = (ph - i) % 2 == 0          # point at ta on the -n side
            sa, sb = (sL, sR) if a_cusp else (sR, sL)
            c = (sb - sa) * 0.343
            curves.append(loc(bez([(ta, sa), (ta, sa + c), (tb, sb - c), (tb, sb)])))
        e1, e2 = 0.0786 * W, 0.2553 * W
        for side, sv in ((1, sR), (-1, sL)):
            pts = [i * q for i in range(k + 1) if ((ph - i) % 2 == 1) == (side == 1)]
            for ta, tb in zip(pts, pts[1:]):
                curves.append(loc(bsp([(ta, sv), (ta, sv + side * e1), ((ta + tb) / 2, sv + side * e2), (tb, sv + side * e1), (tb, sv)])))
            for t_r, t_end in ((pts[0], 0.0), (pts[-1], L)) if pts else ():
                if abs(t_r - t_end) < 1e-9: continue
                g = 1 if t_end > t_r else -1
                curves.append(loc(bez([(t_r, sv), (t_r, sv + side * e1), (t_r + g * 0.53 * q, sv + side * 0.166 * W), (t_end, sv + side * 0.166 * W)])))
        st = res.line(None, -2000077, 'proj', eid, annotation=False)
        return [{'t': 'line', 'pts': cv, 'style': st, 'elem': eid, 'layer': 'symbolic'} for cv in curves]

    def underlay_range(self, v, O, Z):
        r = v.get('range') or {}
        ub = r.get('underlay_bottom'); ut = r.get('underlay_top')
        if ub is None or ut is None or abs(ub) > 1e8 or abs(ut) > 1e8: return None
        lo, hi = sorted((ub - O[2], ut - O[2]))
        return lo, hi, (1.0 if Z[2] > 0 else -1.0)                     # heights above the origin; sign of the view depth axis (RCP: -1)

    def underlay(self, under, uw, px_mm, scale, res):
        """projected edges of underlay bodies (halftone), hidden-line removal among themselves"""
        out = []; clipped = []
        for eid, cid, uvw, fid, gs, ov in under:
            T = _clip_tris_halfspace(uvw, np.array([0, 0, 1.0]), uw[1])
            T = _clip_tris_halfspace(T, np.array([0, 0, -1.0]), -(uw[0] - float(os.environ.get('RVT_UNDER_TOL', '0.01')))) if len(T) else T      # top faces lying exactly on the underlay's lower plane (floors at the underlay level, Residential attic) stay
            if len(T): clipped.append((eid, cid, T, gs, ov))
        if not clipped: return out
        P = np.concatenate([c[2].reshape(-1, 3) for c in clipped])
        px = px_mm / 304.8 * scale
        db = DepthBuffer(P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max(), px)
        for c in clipped: db.add(c[2])
        for eid, cid, T, gs, ov in clipped:
            E = _feature_edges(T, None)
            vis = [(a, b) for a, b in db.visible_parts(E, px * 2.0) if np.hypot(*(b[:2] - a[:2])) > px * 0.5]
            if not vis: continue
            st = res.line(gs, cid, 'proj', eid, ov=dict(ov, halftone=True))
            out.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': st, 'elem': eid, 'layer': 'underlay'})
            self.stats['underlay_elements'] += 1
        return out

    JOIN_CATS = {-2000011, -2000032, -2000035, -2000038, -2001300, -2000151}     # walls, floors, roofs, ceilings, structural foundations, ... clean up joins (?)

    def merge_cut_outlines(self, prims):
        """wall-join cleanup: cut regions of one category drawn with the same cut style are unioned, the shared boundaries disappear"""
        from shapely.ops import unary_union
        groups = collections.defaultdict(list); keep = []
        # curtain walls stay out of the union (RVT_CW_NOMERGE): draw() drops prims whose elem is a curtain wall (RVT_CURTAIN_BODY), and a union keyed on a
        # curtain wall took the cut outlines of the ordinary walls joined to it along (rme 2022 E301 plan 535282: wall 573299, 29 ft of 0.709 pt outline missing)
        cw_ = self._curtain_walls() if os.environ.get('RVT_CW_NOMERGE', '1') == '1' and os.environ.get('RVT_CURTAIN_BODY', '1') == '1' else ()
        for p in prims:
            if p['t'] == 'cut' and p.get('cat') in self.JOIN_CATS and not p.get('fill') and p.get('elem') not in cw_:
                st = p['style']; groups[(p['cat'], st['w'], tuple(st['rgb']), tuple(st['dash'] or ()))].append(p)
            else: keep.append(p)
        for k, ps in groups.items():
            regs = []; open_segs = []
            for p in ps:
                closed = [l for l in p['loops'] if len(l) > 3 and np.allclose(l[0], l[-1], atol=1e-6)]
                r = patterns.region(closed)
                if r is not None and len(closed) == len(p['loops']): regs.append(r.buffer(1e-5, join_style=2))
                else: keep.append(p)
            if not regs: continue
            u = unary_union(regs).buffer(-1e-5, join_style=2)
            segs = []; loops = []
            for poly in getattr(u, 'geoms', [u]):
                if poly.is_empty or poly.geom_type != 'Polygon': continue
                for ring in [poly.exterior] + list(poly.interiors):
                    c = list(ring.coords); loops.append([list(q) for q in c])
                    segs += [[list(a), list(b)] for a, b in zip(c, c[1:])]
            keep.append({'t': 'cut', 'loops': loops, 'segs': segs, 'style': ps[0]['style'], 'elem': ps[0]['elem'], 'elems': [p['elem'] for p in ps], 'cat': k[0], 'layer': 'cut'})
        return keep

    @staticmethod
    def _subtract_region(prims, region):
        """line / segs prims with the parts inside a shapely region removed"""
        from shapely.geometry import LineString
        out = []
        for p in prims:
            if p.get('t') == 'line' and p.get('pts') and len(p['pts']) > 1:
                d = LineString([tuple(q[:2]) for q in p['pts']]).difference(region)
                for g in getattr(d, 'geoms', [d]):
                    if g.geom_type == 'LineString' and not g.is_empty: out.append(dict(p, pts=[list(q) for q in g.coords]))
            elif p.get('t') == 'segs' and p.get('segs'):
                segs = []
                for a, b in p['segs']:
                    d = LineString([tuple(a[:2]), tuple(b[:2])]).difference(region)
                    for g in getattr(d, 'geoms', [d]):
                        if g.geom_type == 'LineString' and not g.is_empty: segs.append([list(g.coords[0]), list(g.coords[-1])])
                if segs: out.append(dict(p, segs=segs))
            else: out.append(p)
        return out

    def _sym_cutback(self):
        """Structural Settings symbolic cutback of beams / trusses (StructSettingsElem m_symbolicCutback, paper feet; Snowdon 0.0078125 = 3/32in)"""
        c = self.__dict__.get('_symcb')
        if c is None:
            c = 0.0
            try:
                for e, inf in self.vis.info.info.items():
                    if inf.get('cls') == 'StructSettingsElem':
                        c = float(((self.dec.f.rec(e) or {}).get('fields') or {}).get('m_symbolicCutback') or 0.0); break
            except Exception: c = 0.0
            self._symcb = c
        return c

    def _stick_refs(self, eid):
        """ids a framing member's ends are joined to (m_refs [{m_endStructId, m_endIdx}], free ends dropped), or None when the record has no m_refs"""
        try: refs = ((self.dec.f.rec(eid) or {}).get('fields') or {}).get('m_refs')
        except Exception: return None
        if not isinstance(refs, list): return None
        out = []
        for r in refs:
            o = (r or {}).get('obj') if isinstance(r, dict) else None
            if not isinstance(o, dict) or 'm_endStructId' not in o: return None
            try: i = int(o['m_endStructId'])
            except Exception: return None
            if 0 < i < 2 ** 31: out.append(i)
        return out

    def _stick_trim(self, eid, curves_, v, elems):
        """beam stick symbols in plans stop at the face of the member that supports each end (structural column, or framing whose end it meets),
        then the symbolic cutback further back (paper distance x view scale). Revit 2024 PDF Snowdon Structural S106 (1:96): W18x55 girder lines end
        12.1 / 12.3 pt from the W14x109 column centre = half the column depth 5.37 pt + 3/32in; we ran them to the centre. Supports: elements of the view
        whose plan bbox holds the end point, narrower than 2 ft (axis-aligned columns / members), overlapping in z. Ends without a support stay."""
        bb = self.vis.info.bbox(eid)
        if bb is None: return curves_
        key = id(elems)
        sup = self.__dict__.get('_stick_sup')
        if sup is None or sup[0] != key:
            lst = []
            for e in elems:
                if self.vis.info.info.get(e, {}).get('cat') not in (-2001330, -2001320): continue
                b_ = self.vis.info.bbox(e)
                if b_ is None: continue
                ext = b_[1][:2] - b_[0][:2]
                if float(min(ext)) < 2.0: lst.append((e, b_))
            sup = self._stick_sup = (key, lst)
        cb = self._sym_cutback() * float(v.get('scale') or 100)
        zlo, zhi = float(bb[0][2]), float(bb[1][2]); tol = 0.02
        cand = sup[1]
        refs = self._stick_refs(eid)
        if refs is not None:
            # the member stores what each end is joined to (m_refs m_endStructId, -1 = free end): only those elements trim it, whatever their category
            # or size. Snowdon S106: 6 girder ends lie inside a bearing-wall bbox with a FREE end ref and Revit draws them to the end; the wall-joined ones it trims.
            cand = [(r, self.vis.info.bbox(r)) for r in refs if r != eid]
            cand = [(r, b_) for r, b_ in cand if b_ is not None and float(min(b_[1][:2] - b_[0][:2])) < 2.0 and (os.environ.get('RVT_STICK_WALLS', '1') == '1' or self.vis.info.info.get(r, {}).get('cat') in (-2001330, -2001320))]
        out = []
        for c in curves_:
            q = c.get('pts')
            if q is None or len(q) != 2: out.append(c); continue
            a_ = np.asarray(q[0], float); b_ = np.asarray(q[1], float); dv = (b_ - a_)[:2]; L = float(np.hypot(*dv))
            ext = bb[1][:2] - bb[0][:2]
            if L < 1.0 or L < 0.8 * float(abs(ext @ (dv / L))): out.append(c); continue      # only the member's long axis line (the stick)
            u = dv / L; ends = [a_.copy(), b_.copy()]; done = False
            for k_, (P, uo) in enumerate(((a_, -u), (b_, u))):
                best = None
                for e, sb in cand:
                    if e == eid or sb[0][2] > zhi + 0.1 or sb[1][2] < zlo - 0.1: continue
                    if not (sb[0][0] - tol <= P[0] <= sb[1][0] + tol and sb[0][1] - tol <= P[1] <= sb[1][1] + tol): continue
                    ts = []
                    for ax in (0, 1):
                        m = -uo[ax]
                        if m > 1e-9: ts.append((sb[1][ax] - P[ax]) / m)
                        elif m < -1e-9: ts.append((sb[0][ax] - P[ax]) / m)
                    if not ts: continue
                    t = max(0.0, min(ts))
                    best = t if best is None else max(best, t)
                if best is None: continue
                tr = best + cb
                if tr >= 0.45 * L: continue
                ends[k_][:2] = P[:2] - uo * tr; done = True
            if done: self.stats['stick_trimmed'] += 1; out.append(dict(c, pts=[ends[0].tolist(), ends[1].tolist()]))
            else: out.append(c)
        return out

    def _underlay_occluder(self, v, O, Mv, elems, ztop):
        """plan-space union of the floors/roofs/ceilings of the view lying above z = ztop (shapely geometry or None), cached per (view, z band)"""
        cache = self.__dict__.setdefault('_uocc', {})
        key = (v['id'], round(ztop, 1))
        if key in cache: return cache[key]
        import rvt_elemmesh as E
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        polys = []
        for e in elems:
            inf = self.vis.info.info.get(e) or {}
            if inf.get('cat') not in (-2000032, -2000035, -2000038): continue          # floors, roofs, ceilings
            bb = self.vis.info.bbox(e)
            if bb is None or bb[0][2] < ztop - 1e-6 or bb[0][2] > (v['range'].get('top') or 1e9): continue
            if os.environ.get('RVT_OCC_CUT', '1') == '1' and v['range'].get('cut') is not None and bb[0][2] > v['range']['cut'] + 0.01: continue      # a floor wholly above the cut plane is not displayed, so it cannot hide the beams below (Snowdon L2 / L3 recall .35 / .25 -> back to .86 / .75 without losing L4 / L5)
            try: T = np.asarray(E.element_mesh(self.f.g, e).get('tris') or [], float).reshape(-1, 3, 3)
            except Exception: continue
            for t in ((T - O) @ Mv.T)[:, :, :2]:
                pg = Polygon(t)
                if pg.is_valid and pg.area > 1e-6: polys.append(pg)
        cache[key] = unary_union(polys).buffer(0.01) if polys else None
        return cache[key]

    def repeating_detail(self, eid, W):
        """repeating detail component (a detail curve whose user data names a RepeatingDetailAttributes type: spacing, the detail family, m_number copies along the
        curve; Commercial 'Brick' = family 224202 at 0.21875 ft along the parapet wall): the family's graphics placed at curve start + i * spacing, local x along the
        boundary's first edge, local y along the curve (None when the curve is not a repeating detail)"""
        r = self.f.rec(eid, 'CurveElem')
        if not r: return None
        u = ob_(ob_(r['fields'].get('m_data') or {}).get('m_oUserData') or {}) if r['fields'].get('m_data') else None
        if not u or not u.get('m_symbolId'): return None
        at = self.f.rec(self.f.eid(u.get('m_symbolId')), 'RepeatingDetailAttributes')
        if not at: return None
        af = at['fields']; sym = self.f.eid(af.get('m_detail')); sp = float(af.get('m_spacing') or 0); n = int(u.get('m_number') or 0)
        crv = ob_(ob_(r['fields'].get('m_pCurveDriver') or {}).get('m_pCrv') or {})
        if sym in (None, INVALID) or not sp or n < 1 or not crv.get('m_origin'): return None
        d = np.asarray(crv['m_dirVec'], float); d /= np.linalg.norm(d)
        p0 = np.asarray(crv['m_origin'], float) + d * float((crv.get('m_endParams') or [0.0])[0])
        bx = None
        for b in u.get('m_oBoundary') or []:
            bo = ob_(b)
            if bo.get('m_dirVec') and abs(float(np.dot(np.asarray(bo['m_dirVec'], float), d))) < 0.5: bx = np.asarray(bo['m_dirVec'], float); break
        if bx is None: return None
        bx /= np.linalg.norm(bx)
        if u.get('m_bMirrored'): bx = -bx
        Rm = np.stack([bx, d, np.cross(bx, d)], axis=1)           # columns: local x, y, z in world
        out = {'curves': [], 'solids': [], 'texts': [], 'fills': [], 'instances': []}
        for i in range(n):
            W.walk_record(sym, Rm, p0 + d * (i * sp), 1, out)
        self.stats['repeating_detail_copies'] += n
        self.__dict__.setdefault('_rep_ids', set()).add(eid)
        return out

    def _gs_hidden(self, ev, gs):
        """graphics style whose (sub)category is hidden in the view's V/G (Snowdon L2: structural framing 'Location Lines')"""
        if gs in (None, -1): return False
        hc = self.__dict__.get('_hid_cache')
        if hc is None or hc[0] is not ev:
            hc = (ev, self.vis.hidden_categories(self.vis.effective(ev))[0]); self._hid_cache = hc
        st = self.doc['gstyles'].get(gs)
        if not st: return False
        c = st.get('cat')
        if c == -2001322 and (ev or {}).get('kind') == '3d' and os.environ.get('RVT_GIRDER_3D_HIDE', '1') == '1': return True      # Girder subcategory solids double the beam body with pen 6 edges; Revit 3D views show the body only (Snowdon Structural CoverSheet 3D: P .802 -> .863, R .965 unchanged)
        if os.environ.get('RVT_HIDE_GSCAT') and str(c) in os.environ['RVT_HIDE_GSCAT'].split(','): return True      # debug: hide a subcategory
        return c in hc[1]

    def _elevation_swing(self, gs):
        c = self.__dict__.setdefault('_esw', {})
        if gs not in c:
            st = self.doc['gstyles'].get(gs) or {}
            c[gs] = ((self.doc['categories'].get(st.get('cat')) or {}).get('name') == 'Elevation Swing')
        return c[gs]

    def drawable_gs(self, gs):
        """geometry styled with an internal (non-API) category - wall layer/reference planes, location lines - is never drawn"""
        if gs in (None, -1): return True
        st = self.doc['gstyles'].get(gs)
        if not st: return True
        c = st.get('cat')
        if c == -2000083: return False          # family reference lines (green dashed, unnamed in projects: 2020 Residential elevation tag)
        return c is None or c >= 0 or c in CAT_TYPES or str(c) in self.dec.cat_names

    def text_note(self, eid, O, Mv, scale, cls='TextNote'):
        """TextNote (or family label TagNote) record -> text prim in view coordinates (origin model, sizes paper -> model by the view scale)"""
        r = self.f.rec(eid, cls)
        if not r: return None
        fl = r['fields']
        raw = (fl.get('m_oSavedRtfData') or {}).get('obj', {}).get('m_arrRtfStream')
        txt = gfx.rtf_text(raw) if raw is not None else ''
        tt = self.doc['text_types'].get(self.f.eid(fl.get('m_attrId'))) or {}
        font = self.doc['fonts'].get(tt.get('font')) or {}
        fl_ = fl.get('m_flags') or 0
        size = font.get('size') or 0.0078
        fs = None
        if raw is not None and not (cls == 'TagNote' and font.get('size')):      # a label's RTF carries the rich-edit default (fs24), its type's font has the real size
            fs = gfx.rtf_runs(raw).get('fs')
            if fs: size = fs / 2 / 72 / 12 * 0.72          # first run's em size (half points) -> Revit text size
        org = ((np.asarray(fl['m_orig'], float) - O) @ Mv.T)[:2].tolist()
        x = (Mv @ np.asarray(fl.get('m_baseVec') or [1, 0, 0], float))[:2].tolist()
        from .sheet import SheetComposer
        wid = (fl.get('m_lineWidth') or 0) * scale
        wid_w = note_wrap_width(fl.get('m_lineWidth') or 0, cls, size / 0.72) * scale      # wrap width (Revit measures text wider than it prints); wid still places the box
        ind = gfx.rtf_indents(raw) if raw is not None and os.environ.get('RVT_RTF_INDENT', '1') == '1' else None
        if ind is not None and len(ind) != len(txt.split('\n')): ind = None
        lst = gfx.rtf_list_lines(raw) if ind is not None and os.environ.get('RVT_RTF_LIST', '1') == '1' else None
        tab_ft = None
        if lst and any(lst):
            # list paragraphs: Revit's PDF puts the number one Tab Size (text type parameter -1006326) in and the item text one Tab Size after
            # the number's start (Snowdon covers, same RTF \fi-360\li720: 1/2" type -> numbers at 36 pt, 1/4" type -> at 18 pt)
            try: tab_ft = float(self.dec._paramset(self.f.rec(self.f.eid(fl.get('m_attrId')))['fields']).get(-1006326) or 0) or None
            except Exception: tab_ft = None
            if tab_ft: ind = [int(round(tab_ft * 12 * 1440)) if l_ else t_ for t_, l_ in zip(ind, lst)]
            else: lst = None
        indl = None; lstl = None
        psty = None
        if raw is not None and os.environ.get('RVT_WRAP_RUNS', '1') == '1':
            # per-paragraph per-character (bold, italic) so wrap_text measures bold runs bold (RVT_WRAP_RUNS=0: whole note in the type's style)
            try:
                pr_ = _carry_runs(txt, gfx.rtf_styled(raw), txt)
                if pr_ is not None: psty = [[(b_, i_) for t_, b_, i_ in ln for _ in t_] for ln in pr_]
            except Exception: psty = None
        if ind is not None:
            # paragraph left indents (\li / \fi, twips) -> per final line offsets in model feet; each paragraph wraps in the width left of its indent
            tw = lambda t_: t_ / 1440.0 / 12.0 * scale
            outl, indl, lstl = [], [], []
            for k_, (para, t_) in enumerate(zip(txt.split('\n'), ind)):
                l_ = bool(lst and lst[k_])
                ws = [para]
                avail = wid_w - tw(max(t_, 0)) - (tab_ft * scale if l_ else 0.0)          # list item text starts one tab after the number
                if wid and para and not fl.get('m_bNoWrapping'): ws = wrap_text(para, max(avail, wid_w * 0.2), size * scale / 0.72, font.get('name') or 'Arial', bool(tt.get('bold')), break_words=('note' if note_breaks_words(cls) else False), char_width=wid, styles=[psty[k_]] if psty else None).split('\n')
                outl += ws; indl += [tw(t_)] * len(ws); lstl += [l_] * len(ws)
            txt = '\n'.join(outl)
        elif wid and txt and not fl.get('m_bNoWrapping'): txt = wrap_text(txt, wid_w, size * scale / 0.72, font.get('name') or 'Arial', bool(tt.get('bold')), break_words=('note' if note_breaks_words(cls) else False), char_width=wid, styles=psty)
        runs = None
        if raw is not None and os.environ.get('RVT_VIEWTEXT_RUNS', '1') == '1':
            try: runs = _carry_runs(gfx.rtf_text(raw), gfx.rtf_styled(raw), txt)
            except Exception: runs = None
        pr = {'t': 'text', 'text': txt, 'origin': org, 'x': x, 'size': size * scale, 'font': font.get('name') or 'Arial',
                'bold': tt.get('bold'), 'italic': tt.get('italic'), 'halign': SheetComposer._halign(fl_), 'valign': SheetComposer._valign(fl_), 'anchor': True,
                'elem': eid, 'layer': 'text', 'width': (fl.get('m_lineWidth') or 0) * scale, 'width_scale': tt.get('width_scale') or 1.0}
        if runs: pr['runs'] = runs
        # an explicit RTF size (\fsN half points) prints exactly N / 2 pt, also from 45 pt up where type sizes gain 0.5 pt (Revit 2022 / 2023 PDF
        # rst_basic S001 'Autodesk  Revit' / 'Basic Structural Sample Project' \fs143: 71.5 pt, ours 72.0, second line 3.1 pt low; RVT_PTSNAP_RTFEXACT)
        if fs and os.environ.get('RVT_PTSNAP_RTFEXACT', '1') == '1': pr['pt_exact'] = True
        if indl and any(indl): pr['indents'] = indl
        if lstl and any(lstl) and tab_ft: pr['list'] = lstl; pr['tab'] = tab_ft * scale
        return pr

    PART_DEFAULT = {'Grid': ('bubble', 'bubble'), 'Level': ('bubble', 'bubble'), 'IndependentTag': ('head', 'head'), 'RoomTag': ('head', 'head'), 'SpaceTag': ('head', 'head'),
                    'AreaTag': ('head', 'head'), 'InteriorElev': ('head', 'arrow'), 'Section': ('head', 'head'), 'SpotElevation': ('target', 'target'), 'TextNote': ('frame', 'frame')}
    PAPER_LAYERS = {'annotation', 'annotation_fill', 'text', 'datum'}

    @staticmethod
    def _tagbox_ends(prims, tb):
        """2022+ tag leaders (annot.cell_leaders): the end is on the tagged element's drawn extent (lines and fills, view coordinates), on the box edge
        facing the previous leader point along the dominant axis, at the box centre on the other axis, + m_endOffset; then the arrowhead
        (LeaderStyle: filled / closed / open, full angle, size x scale). Revit 2026 S600: bar ends at the bar's right end, mid-thickness"""
        ext = {}
        want = {p['_tagbox'][0] for p in tb}
        for p in prims:
            e = p.get('elem')
            if e not in want or p.get('_tagbox') is not None or p.get('layer') in ('text', 'annotation', 'annotation_fill'): continue
            for A in ([p['pts']] if p.get('pts') is not None and len(p['pts']) else []) + list(p.get('loops') or []) + list(p.get('segs') or []):
                A = np.asarray(A, float)
                if A.ndim == 2 and len(A):
                    lo, hi = A[:, :2].min(0), A[:, :2].max(0); c = ext.get(e)
                    ext[e] = (lo, hi) if c is None else (np.minimum(c[0], lo), np.maximum(c[1], hi))
        out = []
        for p in tb:
            tg, eo, st, scale = p.pop('_tagbox')
            pts = p['pts']; prev = np.asarray(pts[-2], float)
            if tg in ext:
                lo, hi = ext[tg]; c = (lo + hi) / 2; d = prev - c
                end = c.copy(); straight = len(pts) == 2
                if abs(d[0]) >= abs(d[1]):
                    end[0] = hi[0] if d[0] > 0 else lo[0]
                    if straight: end[1] = min(max(prev[1], lo[1]), hi[1])      # straight leader: level with the head where the box allows (Revit S600 'Beam to Column Connection'), elbowed: box centre (pier bars 919537 / 919544)
                else:
                    end[1] = hi[1] if d[1] > 0 else lo[1]
                    if straight: end[0] = min(max(prev[0], lo[0]), hi[0])
                pts[-1] = (end + np.asarray(eo, float)).tolist()
            a = np.asarray(pts[-1], float); u = prev - a; L_ = float(np.linalg.norm(u))
            if not st or L_ < 1e-9: continue
            u = u / L_; n = np.array([-u[1], u[0]]); L = float(st['size']) * scale; w = L * math.tan(float(st['ang']) / 2)
            b1, b2 = a + u * L + n * w, a + u * L - n * w
            k0 = len(out)
            if st.get('filled'):
                out.append({'t': 'fill', 'loops': [[a.tolist(), b1.tolist(), b2.tolist(), a.tolist()]], 'color': [0, 0, 0], 'elem': p['elem'], 'layer': 'annotation_fill', 'part': 'arrow'})
                out.append({'t': 'line', 'pts': [a.tolist(), b1.tolist(), b2.tolist(), a.tolist()], 'style': p.get('style'), 'elem': p['elem'], 'layer': 'annotation', 'part': 'arrow'})
            else:
                out.append({'t': 'line', 'pts': [b1.tolist(), a.tolist(), b2.tolist()] + ([b1.tolist()] if st.get('closed') else []), 'style': p.get('style'), 'elem': p['elem'], 'layer': 'annotation', 'part': 'arrow'})
            if 'order' in p:
                for q in out[k0:]: q['order'] = p['order']      # _finish runs after _apply_draw_order: without the leader's paint order the arrowheads sank under the detail items' masking regions (S600 fan of 'Stirrups @ 3\" OC Top' inside the pier mask 901469)
        return out

    def _finish(self, prims, O, Mv):
        """control-API keys on every prim (all optional for consumers, see CONTROL-API-ANSWERS.md): cat (category id of the owner element),
        paper (sizes are paper sizes: grow with the view scale), part (sub-part of the element: text | line | leader | arrow | witness | head | frame ...),
        anchor (world feet point the annotation sits at: its first point)"""
        info = self.vis.info.info; first = {}
        for p in prims:
            if '_tagged' in p and p['_tagged'] is None: del p['_tagged']
        tb = [p for p in prims if p.get('_tagbox') is not None]
        if tb: prims.extend(self._tagbox_ends(prims, tb))
        lead = [p for p in prims if p.get('_tagged') is not None]
        if lead:                                                  # tag leaders end on the tagged element's drawn geometry, nearest to the tag head
            byel = {}
            for p in prims:
                if p.get('elem') is not None and p.get('layer') in ('cut', 'projection', 'symbolic', 'cut_fill', 'underlay') and p['t'] in ('line', 'segs', 'cut'):
                    byel.setdefault(p['elem'], []).append(p)
            for p in lead:
                tg = p.pop('_tagged'); pl = byel.get(tg)
                if not pl: continue
                h = np.asarray(p['pts'][-2], float); best = None
                for q in pl:
                    for sg in ([q['pts']] if q['t'] == 'line' else q['segs']):
                        A = np.asarray(sg, float)[:, :2]
                        for a_, b_ in zip(A[:-1], A[1:]):
                            ab = b_ - a_; L2 = float(ab @ ab)
                            t_ = 0.0 if L2 < 1e-12 else min(max(float((h - a_) @ ab) / L2, 0.0), 1.0)
                            c_ = a_ + ab * t_; dd = float(np.linalg.norm(c_ - h))
                            if best is None or dd < best[0]: best = (dd, c_)
                if best is not None: p['pts'][-1] = best[1].tolist()
        for p in prims:
            e = p.get('elem')
            if e is None: continue
            if 'cat' not in p:
                c = datum_cat(info.get(e) or {})
                if c is not None and c != INVALID: p['cat'] = c
            p.setdefault('paper', p.get('layer') in self.PAPER_LAYERS)
            if 'part' not in p:
                lp, fp = self.PART_DEFAULT.get((info.get(e) or {}).get('cls'), ('line', 'fill'))
                p['part'] = 'text' if p['t'] == 'text' else fp if p['t'] == 'fill' else lp
            if p['paper'] and e not in first:
                q = p.get('origin') if p.get('origin') is not None else (p.get('pts') or [None])[0]
                if q is not None: first[e] = q
        Mi = np.linalg.inv(Mv)
        for p in prims:
            q = first.get(p.get('elem'))
            if q is not None and p['paper'] and 'anchor' not in p:
                p['anchor'] = (np.asarray([q[0], q[1], 0.0], float) @ Mi.T + O).tolist()
        return prims

    ZIGZAG = [(-0.0427, -0.0203), (-0.025, 0.0526), (0.025, -0.0536), (0.0427, 0.0193)]      # cut mark zigzag, paper inches about the diagonal's centre
    CUT_MARK_SLOPE = 0.4675                                                                  # 25 degrees (Residential and Commercial DXF)

    def stairs_symbol(self, eid, v, O, Mv, scale, res):
        """plan symbol of a straight single-run stair as Revit draws it (read off the DXF of 2020 Residential / Commercial): riser line + nosing line
        (1 in beyond) per boundary, stringer lines with end caps, and, when the cut plane crosses the stair, the cut mark (25 degree diagonal across
        the run with a zigzag at its centre) at boundary floor((cut - base - eps) / riser) - 1; boundaries before it are drawn as stairs below the
        cut (nosing lines dashed 'Overhead'), after it as stairs above (solid). A stair wholly below the cut inside the view range: all 'below'.
        Returns (prims, element ids replaced) or None when not handled (underlay stairs, several runs, landings)."""
        f = self.f; st = f.rec(eid, 'StairsElement'); sf = st['fields']
        runs = [f.eid(x) for c in (sf.get('m_cellList') or {}).get('obj', {}).get('m_cells', []) for x in (c.get('obj') or {}).get('m_runAndLandings') or []]
        sups = [f.eid(x) for c in (sf.get('m_cellList') or {}).get('obj', {}).get('m_cells', []) for x in (c.get('obj') or {}).get('m_supports') or []]
        if len(runs) != 1 or not f.rec(runs[0], 'StairsRun'): return None
        rf = f.rec(runs[0])['fields']
        s0 = np.asarray(ob(rf['m_oStartRiser'])['m_origin'], float); s1 = np.asarray(ob(rf['m_oEndRiser'])['m_origin'], float)
        nrs = int(sf.get('m_actualNumberOfRisers') or 0); rh = float(sf.get('m_actualRiserHeight') or 0.0)
        zb = float(rf.get('m_bottomElevation') or 0.0); zt = zb + float(sf.get('m_stairsHeight') or 0.0)
        L = float(np.linalg.norm((s1 - s0)[:2]))
        rg = v.get('range') or {}
        cut = rg.get('cut'); depth = rg.get('depth')
        if nrs < 2 or L < 1e-6 or not rh or cut is None or depth is None: return None
        if zb < cut < zt: kb = max(math.floor((cut - zb - 1e-6) / rh) - 1, 0)
        elif zt <= cut and zb >= depth - 1e-6: kb = None
        else: return None
        half = float(rf.get('m_actualRunWidth') or 0.0) / 2
        if half <= 0: return None
        sw = float(rf.get('m_leftStringerWidth') or 2 / 12)
        tread = L / (nrs - 1)
        P = lambda p: ((np.asarray(p, float) - O) @ Mv.T)[:2]
        a, b = P(s0), P(s1); d = (b - a) / np.linalg.norm(b - a)
        if abs(d[0]) > 1e-3: return None                      # runs along the view's x: cut mark orientation not read off yet
        sg = 1.0 if d[1] > 0 else -1.0
        cx = a[0]; xl, xr = cx - half, cx + half; xol, xor_ = cx - half - sw, cx + half + sw
        cat = -2000921
        st_solid = res.line(None, cat, 'proj', eid, annotation=False)
        st_dash = res.line(None, cat, 'proj', eid, annotation=False, ov={'proj_pattern': self._overhead_pattern()})
        nos = 1 / 12.0; K = self.CUT_MARK_SLOPE
        cy = a[1] + sg * kb * tread if kb is not None else None
        out = []
        def seg(p0, p1, style, part='tread'):
            if np.linalg.norm(np.asarray(p1) - np.asarray(p0)) > 1e-6:
                out.append({'t': 'line', 'pts': [np.asarray(p0, float).tolist(), np.asarray(p1, float).tolist()], 'style': style, 'elem': eid, 'layer': 'symbolic', 'part': part})
        def is_above(x, y): return (y - (cy + (x - cx) * K)) * sg > 0          # beyond the cut mark, toward the top of the stair
        def across(y, below_style):
            if kb is None: seg((xl, y), (xr, y), below_style); return
            ya, yb = is_above(xl, y), is_above(xr, y)
            if ya and yb: seg((xl, y), (xr, y), st_solid); return
            if not ya and not yb: seg((xl, y), (xr, y), below_style); return
            xs = cx + (y - cy) / K; gx = 0.0427 * scale / 12.0
            near = abs(y - cy) < 0.0536 * scale / 12.0
            lo, hi = (xs - gx, xs + gx) if near else (xs, xs)
            seg((xl, y), (lo, y), st_solid if ya else below_style); seg((hi, y), (xr, y), below_style if ya else st_solid)
        for i in range(nrs):
            y = a[1] + sg * i * tread
            across(y, st_solid)
            if i < nrs - 1: across(y + sg * nos, st_dash if (kb is None or i < kb) else st_solid)
        for x in (xl, xr, xol, xor_):                          # stringer lines: below the cut mark one style, above another (both solid here)
            if kb is None: seg((x, a[1]), (x, b[1]), st_solid, 'stringer')
            else:
                yd = min(max(cy + (x - cx) * K, min(a[1], b[1])), max(a[1], b[1]))
                seg((x, a[1]), (x, yd), st_solid, 'stringer'); seg((x, yd), (x, b[1]), st_solid, 'stringer')
        for y in (a[1], b[1]):
            seg((xl, y), (xol, y), st_solid, 'stringer'); seg((xr, y), (xor_, y), st_solid, 'stringer')
        if kb is not None:                                     # cut mark: diagonal with a zigzag at its centre
            zig = [(cx + zx * scale / 12.0, cy + zy * scale / 12.0) for zx, zy in self.ZIGZAG]
            seg((xol, cy + (xol - cx) * K), zig[0], st_solid, 'cutmark')
            for k in range(3): seg(zig[k], zig[k + 1], st_solid, 'cutmark')
            seg(zig[3], (xor_, cy + (xor_ - cx) * K), st_solid, 'cutmark')
        return out, set(runs) | set(sups) | {eid}

    def _hidden_pattern(self):
        for want in ('Hidden', 'Hidden 3/32"', 'Hidden 1/8"', 'Hidden 3mm'):
            for k, lp in self.doc['line_patterns'].items():
                if str(lp.get('name')) == want: return k
        return None

    def _overhead_pattern(self):
        for k, lp in self.doc['line_patterns'].items():
            if str(lp.get('name')) in ('Overhead 1/16"', 'Overhead'): return k
        return None

    def path_of_travel(self, eid, O, Mv, res, cat, scale=50):
        """Path of Travel (egress analysis): the polyline of its curve loop in the path's line style, with a node dot at every vertex"""
        r = self.f.rec(eid, 'PathOfTravel'); fl = r['fields']
        pts = pot_points(r)
        if os.environ.get('RVT_DBG_POT'): print('DBGPOT', eid, len(pts), [[round(x, 2) for x in p[:2]] for p in pts], flush=True)
        if len(pts) < 2: return []
        P = [((np.asarray(p, float) - O) @ Mv.T)[:2].tolist() for p in pts]
        st = res.line(self.f.eid(fl.get('m_lineStyle')), cat, 'proj', eid, annotation=True)
        out = [{'t': 'line', 'pts': P, 'style': st, 'elem': eid, 'layer': 'annotation', 'part': 'line'}]
        rgb = st.get('rgb') if isinstance(st, dict) else None
        if os.environ.get('RVT_POT_DOTS', '1') == '1':       # start dot: diameter 2.5 mm paper (Revit overlay, 1:50); no dots at the bends
            rr = 1.25 / 304.8 * scale
            for q in P[:1]:
                out.append({'t': 'fill', 'loops': [[[q[0] + rr * math.cos(a_ * math.pi / 12), q[1] + rr * math.sin(a_ * math.pi / 12)] for a_ in range(25)]], 'color': rgb if rgb else [0, 0, 0], 'elem': eid, 'layer': 'annotation_fill'})
        return out

    def stairs_path(self, eid, v, O, Mv, scale, res, cat):
        """stair path (StairsPathElement): line along the run centre with an open 90 degree arrow (type's arrowhead) and UP / DN text.
        Rules read off Revit's DXF (Residential + Commercial, 7 views): the path stops m_distanceToCutMark (1/8" paper) before the break line;
        the break sits at the riser line floor((4 ft - eps) / riser) - 1 treads from the run start (4 ft = the view's cut offset above the stair base);
        a stair that is only in the underlay (below the view range depth) shows UP over its whole length; a stair inside the range but wholly
        below the cut shows DN from the top end, as long as the same 4 ft rule gives; texts: UP centred under the start (gap 5.3 model inches),
        DN left of the top end (9 model inches)."""
        f = self.f; r = f.rec(eid, 'StairsPathElement'); fl = r['fields']
        stid = f.eid(fl['m_stairsLinkElementId']['m_linkInstOrHostId'])
        st = f.rec(stid); sf = st['fields']
        runs = [f.eid(x) for c in (sf.get('m_cellList') or {}).get('obj', {}).get('m_cells', []) for x in (c.get('obj') or {}).get('m_runAndLandings') or []]
        runs = [x for x in runs if f.rec(x, 'StairsRun')]
        if len(runs) != 1: return []
        rf = f.rec(runs[0])['fields']
        s0 = np.asarray(ob(rf['m_oStartRiser'])['m_origin'], float); s1 = np.asarray(ob(rf['m_oEndRiser'])['m_origin'], float)
        nrs = int(sf.get('m_actualNumberOfRisers') or 0); rh = sf.get('m_actualRiserHeight') or 0.5
        zb = float(rf.get('m_bottomElevation') or 0.0); zt = zb + float(sf.get('m_stairsHeight') or 0.0)
        L = float(np.linalg.norm((s1 - s0)[:2]))
        if nrs < 2 or L < 1e-6: return []
        tread = L / (nrs - 1)
        rg = v.get('range') or {}
        cut = rg.get('cut'); depth = rg.get('depth'); off = (rg.get('offsets') or [4.0])[0] or 4.0
        if cut is None: return []
        gap = (path(f.rec(f.eid(fl.get('m_typeId')))['fields'], 'm_distanceToCutMark') or 0.0104167) * scale
        P = lambda p: ((np.asarray(p, float) - O) @ Mv.T)[:2]
        a, b = P(s0), P(s1); d = b - a; d /= np.linalg.norm(d)
        cutcase = False
        if zb < cut < zt:                                   # crossed by the cut plane: UP to the break
            up = True; cutcase = True
            n = max(math.floor((cut - zb - 1e-6) / rh) - 1, 0)
            p_start, p_end = a, a + d * max(n * tread * 1.0 - gap, 0.0)
        elif depth is not None and zb >= depth - 1e-6 and zt <= cut:     # inside the range, wholly below the cut: DN from the top
            up = False
            n = max(math.floor((off - 1e-6) / rh) - 1, 0)
            ln = L if (zt - zb) <= off else min(L, n * tread)
            p_start, p_end = b, b - d * ln
        else:                                               # underlay: UP over the whole run
            up = True; p_start, p_end = a, b
        dd = (p_end - p_start) / (np.linalg.norm(p_end - p_start) or 1.0)
        st_ = res.line(None, cat, 'proj', eid, annotation=True)
        out = [{'t': 'line', 'pts': [p_start.tolist(), p_end.tolist()], 'style': st_, 'elem': eid, 'layer': 'annotation', 'part': 'line'}]
        al = 1 / 16 * IN * scale
        nrm = np.array([-dd[1], dd[0]])
        for sg in (1, -1):
            out.append({'t': 'line', 'pts': [p_end.tolist(), (p_end - dd * al + nrm * sg * al).tolist()], 'style': st_, 'elem': eid, 'layer': 'annotation', 'part': 'arrow'})
        tt = self.doc['text_types'].get(f.eid(path(f.rec(f.eid(fl.get('m_typeId')))['fields'], 'm_textTypeId'))) or {}
        font = self.doc['fonts'].get(tt.get('font')) or {}
        size = (font.get('size') or 3 / 32 * IN) * scale
        txt = fl.get('m_upText') if up else fl.get('m_downText')
        if txt and (fl.get('m_showUpText') if up else fl.get('m_showDownText')):
            if cutcase:     # centred beyond the start, 5.3 model inches clear of the run (box top edge on the far side)
                c = p_start - dd * (5.3 / 12 + size / 2)
                org = np.array([c[0], c[1] + size / 2]); halign = 1
            else:           # whole-run / DN paths: left of the start, 0.185" paper, box top 0.048" paper above it (Residential DXF at 1:48 and 1:96)
                org = np.array([p_start[0] - 0.185 * IN * scale, p_start[1] + 0.048 * IN * scale]); halign = 0
            out.append({'t': 'text', 'text': txt, 'origin': org.tolist(), 'x': [1.0, 0.0], 'size': size, 'font': font.get('name') or 'Arial', 'halign': halign, 'valign': 0,
                        'anchor': True, 'elem': eid, 'layer': 'text', 'part': 'text'})
        return out

    def family_region_fill(self, eid, solids, O, Mv, scale, res):
        """FilledRegion whose graphics are planar solids -> fill / hatch prims from its type (FilledRegionAttributes: m_fillPatternElemId,
        m_lineAndTextAttr.m_categoryId = colour; the region's m_bMasking = white masking region)"""
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        fl = (self.f.rec(eid) or {}).get('fields') or {}
        pg = []
        for s in solids:
            T = self._tess(s)
            if T is None or not len(T[0]): continue
            for t in (np.asarray(T[0], float).reshape(-1, 3, 3) - O) @ Mv.T:
                q = Polygon(t[:, :2])
                if q.area > 0: pg.append(q)
        if not pg: return []
        u = unary_union(pg).buffer(0)
        geoms = getattr(u, 'geoms', [u])
        loops = []
        for g_ in geoms:
            if g_.is_empty: continue
            loops.append([list(c) for c in g_.exterior.coords]); loops += [[list(c) for c in r.coords] for r in g_.interiors]
        if not loops: return []
        if fl.get('m_bMasking'):
            return [{'t': 'fill', 'loops': loops, 'color': [255, 255, 255], 'elem': eid, 'layer': 'mask'}]
        at = (self.f.rec(self.f.eid(fl.get('m_attrId'))) or {}).get('fields') or {}
        pid = self.f.eid(at.get('m_fillPatternElemId'))
        lt = at.get('m_lineAndTextAttr') or {}
        col = None
        try:                                                      # the type's colour = line colour of its own sub-category's graphics style (Solid Black / Solid Blue / white)
            cr_ = (self.f.rec(self.f.eid(lt.get('m_categoryId'))) or {}).get('fields') or {}
            gs_ = [self.f.eid(x) for x in (cr_.get('m_gstyleIds') or [])]
            col = self._region_rgb(gs_[0], res) if gs_ else None
        except Exception: col = None
        col = col or [0, 0, 0]
        pat = self.doc['fill_patterns'].get(pid) if pid not in (None, -1) else None
        if pat is not None and not pat.get('solid'):
            reg = patterns.region(loops)
            if reg is None: return []
            return [{'t': 'segs', 'segs': patterns.hatch(reg, pat, scale, view_rot=0.0), 'style': {'w': _hatch_w(self.doc, scale), 'rgb': col, 'dash': None}, 'elem': eid, 'layer': 'symbolic_fill'}]
        return [{'t': 'fill', 'loops': loops, 'color': col, 'pattern': pid, 'elem': eid, 'layer': 'symbolic_fill'}]

    def _region_rgb(self, gs, res):
        st = res.line(gs, None, 'proj', None)
        return list(st.get('rgb') or [0, 0, 0]) if st else None

    def text_note_leaders(self, eid, O, Mv, scale, res, cat):
        """text note leaders: anchor -> elbow -> end (polyline) or, with m_bArcLeaders, the circle arc through the three points; arrow head
        of the text type's leader style (Arrow 30 Degree: full angle in param -4293960870.., size on paper) at the end"""
        r = self.f.rec(eid, 'TextNote'); fl = r['fields']
        leaders = fl.get('m_leaders') or []
        out = []
        tt0 = self.f.rec(self.f.eid(fl.get('m_attrId'))) or {}
        tf0 = tt0.get('fields') or {}
        if tf0.get('m_textBoxVisibility') and fl.get('m_orig') and (fl.get('m_trueWidth') or fl.get('m_lineWidth')) and fl.get('m_height'):
            # type 'show border': box around the text, margin = the type's leader offset (paper), width / height = the note's (paper) x scale
            # (Commercial Level 1 'Store fixture layout by store owner': 118 x 59 in = text 103 x 44 + 2 x 7.65 at 1:96)
            gs0 = ((self.f.rec(self.f.eid((tf0.get('m_lineAndTextAttr') or {}).get('m_categoryId'))) or {}).get('fields') or {}).get('m_gstyleIds') or [None]
            mg = (tf0.get('m_leaderOffsetSheet') or 0.0) * scale
            org_ = ((np.asarray(fl['m_orig'], float) - O) @ Mv.T)[:2]
            xv = (Mv @ np.asarray(fl.get('m_baseVec') or [1, 0, 0], float))[:2]; yv = (Mv @ np.asarray(fl.get('m_upVec') or [0, 1, 0], float))[:2]
            w = (fl.get('m_trueWidth') or fl.get('m_lineWidth')) * scale; h = fl['m_height'] * scale
            cs = [org_ + xv * (-mg) + yv * mg, org_ + xv * (w + mg) + yv * mg, org_ + xv * (w + mg) - yv * (h + mg), org_ + xv * (-mg) - yv * (h + mg)]
            out.append({'t': 'line', 'pts': [q.tolist() for q in cs + [cs[0]]], 'style': res.line(gs0[0], cat, 'proj', eid, annotation=True), 'elem': eid, 'layer': 'annotation', 'part': 'frame'})
        if not leaders: return out
        P = lambda p: ((np.asarray(p, float) - O) @ Mv.T)[:2]
        tt = self.f.rec(self.f.eid(fl.get('m_attrId'))) or {}
        tf = tt.get('fields') or {}
        gs = ((self.f.rec(self.f.eid((tf.get('m_lineAndTextAttr') or {}).get('m_categoryId'))) or {}).get('fields') or {}).get('m_gstyleIds') or [None]
        st = res.line(gs[0], cat, 'proj', eid, annotation=True)
        ang = 30 * math.pi / 180; size = 1 / 8 * IN * scale
        ls = self.f.rec(self.f.eid(next((x.get('m_value') for x in (path(tf, 'm_pParamValueSetElementId', 'm_paramSet') or []) if x.get('m_paramId') == 4293960981), None)))
        if ls:
            for x in path(ls['fields'], 'm_pParamValueSetDouble', 'm_paramSet') or []:
                if x.get('m_paramId') == 4293960870: ang = x['m_value']
                elif x.get('m_paramId') == 4293960882: size = x['m_value'] * scale
        for lo in leaders:
            l = lo.get('obj') or lo
            if not l.get('m_end'): continue
            a, e = P(l['m_anchor']), P(l['m_end']); el = P(l.get('m_elbow') or l['m_anchor'])
            pts = [a, el, e]
            if fl.get('m_bArcLeaders') and not l.get('m_bStraight'):
                pts = _arc3(a, el, e) or pts
            out.append({'t': 'line', 'pts': [q.tolist() for q in pts], 'style': st, 'elem': eid, 'layer': 'annotation', 'part': 'leader'})
            if (l.get('m_type') or 0) != 0:
                u = pts[-2] - pts[-1]; n_ = np.linalg.norm(u)
                if n_ > 1e-9:
                    u /= n_; ca, sa = math.cos(ang / 2), math.sin(ang / 2)
                    arm = size / ca
                    for sg in (1, -1):
                        v = np.array([u[0] * ca - sg * u[1] * sa, u[1] * ca + sg * u[0] * sa]) * arm
                        out.append({'t': 'line', 'pts': [e.tolist(), (e + v).tolist()], 'style': st, 'elem': eid, 'layer': 'annotation', 'part': 'arrow'})
        return out

    def materials(self):
        if getattr(self, '_mat', None) is None:
            try:
                import rvt_materials
                bc_ = getattr(self.f, 'bycls', None)
                if bc_ is not None and bc_.get('MaterialElem'):         # subset file: the full-document context is not available, build the table from the loaded records
                    class _Ctx: pass
                    _c = _Ctx(); _c.recs = {r['id']: r for c_ in ('MaterialElem', 'AppearanceAssetElem') for r in bc_.get(c_, [])}
                    rvt_materials._ctx = lambda file, _c=_c: _c
                self._mat = rvt_materials.material_table(self.f.fn)
            except Exception as ex_:
                self._mat = {}
                import traceback, sys; sys.stderr.write('materials(): %r fn=%r\n' % (ex_, getattr(self.f, 'fn', None))); traceback.print_exc()
        return self._mat

    HOST_CATS = {-2000011, -2000032, -2000035, -2000038, -2000040}       # walls, floors, roofs, ceilings, ? (compound structures)

    def _compound_of(self, eid):
        r = self.f.rec(eid)
        if not r: return None
        import re as _re
        for k_, v_ in r['fields'].items():
            if _re.fullmatch(r'm_\w*Attr(ibutes)?Id', k_) and v_ is not None:
                t = self.f.rec(self.f.eid(v_))
                cs = ob((t or {}).get('fields', {}).get('m_pCompoundStructure')) if t else None
                if cs: return cs
        return None

    def cut_fill(self, eid, cid, gs, ov, detail):
        """cut pattern of an element: override > coarse fill of the type (coarse detail, host objects) > material of the cut body > category material"""
        if ov.get('cut_fg_visible') is False: return None
        if ov.get('cut_fg_pattern') is not None: return {'pattern': ov['cut_fg_pattern'], 'color': ov.get('cut_fg_color') or [0, 0, 0]}
        info = self.vis.info.info.get(eid) or {}
        if detail == 1 and cid in self.HOST_CATS:            # coarse: host objects show their type's coarse fill (or nothing); families keep material patterns
            if getattr(self, '_cur_disc', None) in (4, 8, 16) and cid in (-2000032, -2000038, -2000035) and os.environ.get('RVT_MEP_NO_COARSE', '1') == '1':
                # MEP discipline views do not show the coarse scale fill of floors / ceilings / roofs (Revit 2023 PDF rme_basic E101 / E301 Electrical
                # coarse sections: the floor types' coarse 'Solid fill' black is not drawn, only the cut outline; walls keep their solid fill)
                self.stats['mep_no_coarse_fill'] += 1; self._mep_floor_mid = cid == -2000032; return None
            cs_ = self._compound_of(eid)
            if cs_ is not None:                              # the coarse fill lives in the type's compound structure (basement concrete walls)
                pid_ = self.f.eid(cs_.get('m_coarseScaleFillPatternElemId'))
                if pid_ not in (None, -1, INVALID): return {'pattern': pid_, 'color': self._rgb(cs_.get('m_coarseScaleFillColor')) or [0, 0, 0]}
            t = self.type_params(eid)
            if t is not None:
                pid = t.get(-1002106)
                if pid not in (None, -1): return {'pattern': pid, 'color': self._rgb(t.get(-1002110)) or [0, 0, 0]}
                return None
        st = self.doc['gstyles'].get(gs) or {}
        mid = ov.get('_mat')                                  # material of the cut body's faces (compound layers, families)
        if mid in (None, -1) and cid in self.HOST_CATS and os.environ.get('RVT_COMPOUND_CUTFILL', '0') == '1':
            cs_ = self._compound_of(eid)                       # compound host: the cut is its layers' materials, not the category's
            ls_ = [ob(x) for x in (cs_ or {}).get('m_layers') or []]; ls_ = [l for l in ls_ if (l.get('m_layerWidth') or 0) > 1e-6]
            if ls_:
                si_ = cs_.get('m_structuralMaterialLayerIndex'); al_ = [ob(x) for x in cs_.get('m_layers') or []]
                l_ = ls_[0] if len(ls_) == 1 else (al_[si_] if isinstance(si_, int) and 0 <= si_ < len(al_) else max(ls_, key=lambda l: l['m_layerWidth']))
                mid = self.f.eid(l_.get('m_materialId'))
        if mid in (None, -1): mid = st.get('material', -1)
        if mid in (None, -1): mid = ((self.doc['categories'].get(cid) or {}).get('proj') or {}).get('material', -1)
        m = self.materials().get(mid) if mid not in (None, -1) else None
        cp = (m or {}).get('cut_pattern') or {}
        if cp.get('id') is not None: return {'pattern': cp['id'], 'color': cp.get('color') or [0, 0, 0]}
        return None

    @staticmethod
    def _rgb(v):
        from .decode import color
        return color(v) if isinstance(v, int) else v

    def pipe_centerline(self, eid, T2, Mv, cls='RbsPipeCurve'):
        """single-line pipe: the axis of the (clipped) pipe body as one view-space edge, raised to the body's top surface. Axis direction from the pipe's
        location line (m_pCurveDriver.m_pCrv.m_dirVec), position from the body vertices (mean of their projections across the axis), extent from the
        vertices along it -> np.array([[a, b]]) or None"""
        r = self.f.rec(eid, cls)
        if r is None or not len(T2): return None
        crv = ob(ob((r['fields'] or {}).get('m_pCurveDriver') or {}).get('m_pCrv')) or {}
        d = crv.get('m_dirVec')
        if not d: return None
        d = np.asarray(Mv, float) @ np.asarray(d, float); n_ = np.linalg.norm(d)
        if n_ < 1e-9: return None
        d = d / n_
        P = np.asarray(T2, float).reshape(-1, 3); t = P @ d
        Q = P - np.outer(t, d); c = Q.mean(0)
        rad = float(np.sqrt(((Q - c) ** 2).sum(1)).max())
        a, b = c + t.min() * d, c + t.max() * d
        if np.hypot(*(b[:2] - a[:2])) < 1e-6:
            # vertical pipe: a point in plan. Revit draws the single-line rise / drop symbol, a circle 1/8" across on paper (Revit 2024 PDF Snowdon
            # Plumbing P100 at 1/8" = 1'-0": 9 pt circles on every riser)
            if cls != 'RbsPipeCurve' or not getattr(self, '_scale', None) or os.environ.get('RVT_PIPE_RISEDROP', '1') != '1': return None
            r_ = float(os.environ.get('RVT_RISEDROP_IN', '0.125')) / 2 / 12 * self._scale
            top = float(max(a[2], b[2])) + rad + 1e-4
            th = np.linspace(0, 2 * np.pi, 25)
            ring = np.stack([c[0] + r_ * np.cos(th), c[1] + r_ * np.sin(th), np.full_like(th, top)], 1)
            self.stats['pipe_risedrop'] += 1
            return np.stack([ring[:-1], ring[1:]], 1)
        lift = np.array([0, 0, rad + 1e-4])
        return np.array([[a + lift, b + lift]])

    def flex_centerline(self, eid, T2, O, Mv, seg=12):
        """single-line flex duct: its location curve, a Hermite spline (m_NodeArray of parameter / point / tangent), sampled and raised to the top
        of the body -> view-space edges or None (Revit 2020 rme_basic E101 coarse riser section: the flex duct to the diffuser is one curve)"""
        r = self.f.rec(eid, 'RbsFlexDuctCurve')
        if r is None or not len(T2): return None
        crv = ob(ob((r['fields'] or {}).get('m_pCurveDriver') or {}).get('m_pCrv')) or {}
        N = [n for n in (crv.get('m_NodeArray') or []) if isinstance(n, dict) and n.get('m_iPoint') is not None]
        if len(N) < 2: return None
        pts = []
        for a, b in zip(N[:-1], N[1:]):
            h = float(b.get('m_iParametr', 1.0)) - float(a.get('m_iParametr', 0.0)) or 1.0
            p0, p1 = np.asarray(a['m_iPoint'], float), np.asarray(b['m_iPoint'], float)
            m0, m1 = np.asarray(a.get('m_iTangent') or p1 - p0, float), np.asarray(b.get('m_iTangent') or p1 - p0, float)
            for t in np.linspace(0, 1, seg + 1)[(1 if pts else 0):]:
                t2, t3 = t * t, t * t * t
                pts.append((2 * t3 - 3 * t2 + 1) * p0 + (t3 - 2 * t2 + t) * h * m0 + (-2 * t3 + 3 * t2) * p1 + (t3 - t2) * h * m1)
        q = (np.asarray(pts) - O) @ np.asarray(Mv, float).T
        top = float(np.asarray(T2, float)[:, :, 2].max())
        q[:, 2] = np.minimum(q[:, 2] + (top - float(q[:, 2].mean())), top) + 1e-4
        self.stats['flex_singleline'] += 1
        return np.stack([q[:-1], q[1:]], 1)

    def fitting_rings(self, eid, O, Mv):
        """single-line pipe fittings whose centre curves have a vertical leg (tees / elbows that change level): the rise / drop circle,
        1/8" across on paper, at the leg in plan (Revit 2024 PDF Snowdon Plumbing P100: open rings at the tees where branches drop)
        -> list of closed 2D point lists in view coordinates"""
        if not getattr(self, '_scale', None): return []
        if not hasattr(self, '_fcl'): self.fitting_centerline(None, np.zeros((0, 3, 3)), O, Mv)
        r_ = float(os.environ.get('RVT_RISEDROP_IN', '0.125')) / 2 / 12 * self._scale
        th = np.linspace(0, 2 * np.pi, 25); out = []; seen = []
        for r in self._fcl.get(eid, []):
            for c in (r['fields'] or {}).get('m_CenterCurves') or []:
                c = c.get('obj', c) if isinstance(c, dict) else {}
                d = c.get('m_dirVec'); o = c.get('m_origin')
                if d is None or o is None or abs(d[2]) < 0.9: continue
                q = ((np.asarray(o, float) - O) @ np.asarray(Mv, float).T)[:2]
                if any(np.hypot(*(q - s_)) < 1e-3 for s_ in seen): continue
                seen.append(q); out.append(np.stack([q[0] + r_ * np.cos(th), q[1] + r_ * np.sin(th)], 1).tolist())
        return out

    def fitting_centerline(self, eid, T2, O, Mv):
        """single-line pipe fitting: the centre curves of its PipeFittingCenterLine (m_OwnerId = the fitting; lines origin + t dirVec, arcs
        center + r (cos t xVec + sin t yVec) over m_endParams) as view-space edges, raised to the top of the fitting's body -> np.array or None"""
        if not hasattr(self, '_fcl'):
            self._fcl = collections.defaultdict(list)
            for c_ in ('PipeFittingCenterLine', 'ConduitFittingCenterLine', 'DuctFittingCenterLine'):          # conduit fittings keep the same centre curves (Snowdon Electrical 2024)
                try: rs_ = self.f.recs(c_)
                except Exception: rs_ = []
                for r in rs_: self._fcl[self.f.eid((r['fields'] or {}).get('m_OwnerId'))].append(r)
        pts = []
        for r in self._fcl.get(eid, []):
            for c in (r['fields'] or {}).get('m_CenterCurves') or []:
                c = ob(c) if isinstance(c, dict) and 'obj' in c else c
                ep = c.get('m_endParams') or [0.0, 1.0]
                if c.get('m_radius') and c.get('m_center') is not None:
                    n = max(2, int(abs(ep[1] - ep[0]) / (math.pi / 16)) + 1); ts = np.linspace(ep[0], ep[1], n)
                    q = np.asarray(c['m_center'], float) + c['m_radius'] * (np.outer(np.cos(ts), c['m_xVec']) + np.outer(np.sin(ts), c['m_yVec']))
                elif c.get('m_dirVec') is not None and c.get('m_origin') is not None:
                    q = np.asarray(c['m_origin'], float) + np.outer(ep, c['m_dirVec'])
                else: continue
                q = (q - O) @ np.asarray(Mv, float).T
                pts += [(q[i], q[i + 1]) for i in range(len(q) - 1)]
        if not pts or not len(T2): return None
        E = np.array(pts, float)
        top = float(np.asarray(T2, float)[:, :, 2].max())
        E[:, :, 2] = np.minimum(E[:, :, 2] + (top - float(E[:, :, 2].mean())), top) + 1e-4      # on the body's top surface
        return E

    @staticmethod
    def wire_points(fl, seg=24):
        """plan points of a wire (RbsWireCurve): m_rgPoints (start, middle(s), end); m_bDrawCircularArc 1 = the circular arc through start, middle and end
        (Revit 2022 rme_basic Level 2 lighting plan: arc wires between fixtures), else the polyline (chamfered / spline wires: approximated)"""
        raw = fl.get('m_rgPoints') or []
        P = []
        for q in raw:
            q = q[0] if isinstance(q, list) and q and isinstance(q[0], list) else q
            if isinstance(q, (list, tuple)) and len(q) >= 2: P.append([float(q[0]), float(q[1])])
        if len(P) < 2: return None
        P = np.asarray(P, float)
        if len(P) == 3 and fl.get('m_bDrawCircularArc'):
            a, cv, c = P
            b = (a + 2 * cv + c) / 4.0            # the stored middle point is the arc's control vertex: the arc passes halfway between it and the chord (Revit 2022 rme_basic E201 overlay)
            m_ = (a + c) / 2.0; ch_ = float(np.linalg.norm(c - a)); h_ = float(np.linalg.norm(b - m_))
            if os.environ.get('RVT_WIRE_SEMICAP', '1') == '1' and ch_ > 1e-9 and h_ > ch_ / 2.0:
                # at most a half circle: a far control vertex gives the semicircle on the chord toward it (Revit 2024 PDF Snowdon Electrical E204:
                # 5 arc wires with the vertex 3 to 19 chords away print r = chord / 2, sagitta / chord .43 to .49; uncapped they were near-full circles)
                n_ = np.array([-(c - a)[1], (c - a)[0]]) / ch_
                b = m_ + n_ * (ch_ / 2.0) * (1.0 if float((cv - m_) @ n_) >= 0 else -1.0)
            d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
            if abs(d) > 1e-12:
                ux = ((a @ a) * (b[1] - c[1]) + (b @ b) * (c[1] - a[1]) + (c @ c) * (a[1] - b[1])) / d
                uy = ((a @ a) * (c[0] - b[0]) + (b @ b) * (a[0] - c[0]) + (c @ c) * (b[0] - a[0])) / d
                o = np.array([ux, uy]); r = float(np.linalg.norm(a - o))
                ta, tb, tc = (math.atan2(*(q - o)[::-1]) for q in (a, b, c))
                def ccw(t0, t1): return (t1 - t0) % (2 * math.pi)
                sweep = ccw(ta, tc) if ccw(ta, tb) <= ccw(ta, tc) else -ccw(tc, ta)        # the arc from a to c passing through b
                ts = ta + np.linspace(0, sweep, seg + 1)
                return np.stack([o[0] + r * np.cos(ts), o[1] + r * np.sin(ts)], 1)
        deg = int(os.environ.get('RVT_WIRE_SPLINE_DEG', '3'))
        if len(P) >= 3 and not fl.get('m_bDrawCircularArc') and deg > 0:
            # spline wires: the stored points are the control polygon of a clamped B-spline (Revit 2024 PDF Snowdon Electrical E202: the home
            # runs are smooth curves that pass through the ends only, not through the inner vertices)
            return _bspline(P, min(deg, len(P) - 1), seg * (len(P) - 1))
        return P

    def wire_prims(self, eid, O, Mv, res, ov):
        """view-specific electrical wires (no solids) drawn as their 2D curve in the Wires category style"""
        r = self.f.rec(eid, 'RbsWireCurve')
        if r is None: return []
        P = self.wire_points(r['fields'] or {})
        if P is None: return []
        W3 = np.column_stack([P, np.zeros(len(P))])
        uv = ((W3 - np.asarray(O, float) * np.array([1, 1, 0])) @ np.asarray(Mv, float).T)[:, :2]
        st = res.line(None, -2008039, 'proj', eid, ov=ov)
        out = [{'t': 'line', 'pts': uv.tolist(), 'style': st, 'elem': eid, 'layer': 'projection'}]
        if os.environ.get('RVT_WIRE_TICKS', '0') == '1' and getattr(self, '_scale', None):
            try: out += self.wire_marks(r, eid, uv, st)
            except Exception: self.stats['wire_marks_error'] += 1
        return out

    def wire_marks(self, r, eid, uv, st):
        """tick marks (one per hot / neutral / ground conductor, thin lines across the wire, the hot ones 3 pt longer) and the home run arrow
        (filled, beyond the wire end whose connector is not connected), sizes measured on paper in Revit 2024 PDF Snowdon Electrical E202:
        ticks 9.2 pt long, 2.1 pt apart, at the middle of the wire or a quarter along a home run; arrow 9.6 x 3 pt. Off by default
        (RVT_WIRE_TICKS=1): the project's wiring setting that shows ticks is not decoded yet; rme_basic E201 (no ticks in Revit) lost P .007"""
        pt = self._scale / 72.0 / 12.0                                   # one paper point in model feet
        fl = r['fields'] or {}
        cs = (((fl.get('m_pConnectorManager') or {}).get('obj') or {}).get('m_connPtrArray')) or []
        refs = [len(((c.get('obj') or {}).get('m_arrRefs') or [])) for c in cs]
        P = (self.f.params().get(eid) or {}).get('params') or {}
        n = lambda k: int(P.get(k) or 0) if str(P.get(k) or '0').isdigit() else 0
        cond = ['h'] * n('Hot Conductors') + ['n'] * n('Neutral Conductors') + ['g'] * n('Ground Conductors')
        uv = np.asarray(uv, float); seg = np.diff(uv, axis=0); L = np.hypot(seg[:, 0], seg[:, 1]); cum = np.concatenate([[0], np.cumsum(L)])
        if cum[-1] < 1e-9: return []
        flip = len(refs) == 2 and refs[0] == 1 and refs[1] >= 2               # home run at the start: walk the wire backwards
        if flip: uv = uv[::-1]; seg = np.diff(uv, axis=0); L = L[::-1]; cum = np.concatenate([[0], np.cumsum(L)])
        home = len(refs) == 2 and min(refs) == 1
        def at(s_):
            i = int(np.clip(np.searchsorted(cum, s_) - 1, 0, len(L) - 1)); t = (s_ - cum[i]) / (L[i] or 1.0)
            d = seg[i] / (L[i] or 1.0); return uv[i] + t * seg[i], d
        out = []
        tst = dict(st, w=float(os.environ.get('RVT_WIRE_TICK_W', '0.1')), dash=None)
        if cond and not home and not fl.get('m_bDrawCircularArc') and os.environ.get('RVT_WIRE_SPLINE_TICKS', '0') != '1':
            cond = []; self.stats['wire_spline_no_ticks'] += 1          # spline wires between two devices: no ticks in Revit's E202 (the long runs to the junctions)
        if cond:
            c0, d = at(cum[-1] * (0.25 if home else 0.5)); nrm = np.array([-d[1], d[0]])
            sp = 2.1 * pt; half = 4.6 * pt
            for k_, ty in enumerate(cond):
                o = c0 + d * (k_ - (len(cond) - 1) / 2.0) * sp
                lo = half + (3.0 * pt if ty == 'h' else 0.0)
                out.append({'t': 'line', 'pts': [(o + nrm * half).tolist(), (o - nrm * lo).tolist()], 'style': tst, 'elem': eid, 'layer': 'projection', 'part': 'tick'})
            self.stats['wire_ticks'] += len(cond)
        if home and os.environ.get('RVT_WIRE_ARROW', '1') == '1':
            d = seg[-1] / (L[-1] or 1.0); nrm = np.array([-d[1], d[0]]); base = uv[-1]; tip = base + d * 9.6 * pt      # the arrow starts at the wire end and points on
            out.append({'t': 'fill', 'loops': [[(base + nrm * 1.5 * pt).tolist(), tip.tolist(), (base - nrm * 1.5 * pt).tolist()]], 'color': list(st.get('rgb') or [0, 0, 0]),
                        'elem': eid, 'layer': 'symbolic_fill', 'part': 'arrow'})
            self.stats['wire_home_arrows'] += 1
        return out

    SYSTEM_TYPE_CLASSES = ('RbsPipingSystemType', 'RbsHvacSystemType')

    def system_override(self, eid, cid):
        """graphic overrides of the MEP system type an element belongs to (parameter 'System Type', RbsPipingSystemType / RbsHvacSystemType
        m_oSystemOverrides.m_oOverrideGraphicSettings): Snowdon Plumbing sanitary pipes print green (m_color 65280), domestic cold water blue"""
        if cid not in MEP_SYSTEM_CATS or os.environ.get('RVT_SYSTEM_OV', '1') != '1': return None
        try: tid = ((self.fe.params().get(eid) or {}).get('params') or {}).get('System Type|ElementId')
        except Exception: return None
        if not isinstance(tid, int) or tid < 0: return None
        memo = self.__dict__.setdefault('_sys_ov', {})
        if tid not in memo:
            r = self.f.rec(tid, self.SYSTEM_TYPE_CLASSES); d = None
            if r:
                so = ob((r['fields'] or {}).get('m_oSystemOverrides')) or {}
                try: d = self.dec.ogs(so.get('m_oOverrideGraphicSettings')) or None
                except Exception: d = None
            memo[tid] = d
        return memo[tid]

    def matchlines(self, v, O, Mv, res, prims):
        """matchlines (category Matchline -2000193) in plan views: the lines of the matchline's sketch (its own record keeps no graphics) in
        the Matchline object style (Revit 2023 PDF rme_basic E201: two heavy dashed lines across the Level 2 lighting plan)"""
        if -2000193 in self.vis.hidden_categories(self.vis.effective(v))[0]: return
        for r in self.f.recs('Matchline') or []:
            fl = r.get('fields') or {}
            if str(fl.get('m_isHidden', '0')) == '1': continue
            sk = self.f.eid(fl.get('m_sketchId'))
            g = self.f.graphics(sk) if sk not in (None, -1) else None
            if not g: continue
            segs = []
            def walk(n):
                o = n.get('obj') if isinstance(n, dict) and 'obj' in n else n
                if not isinstance(o, dict): return
                if self.f.tagname(n.get('ptr')) == 'GLine' and 'm_origin' in o:
                    a, b = (o.get('m_endParams') or [0, 0])[:2]; P0 = np.asarray(o['m_origin'], float); d = np.asarray(o['m_dirVec'], float)
                    segs.append((P0 + a * d, P0 + b * d))
                for s_ in o.get('m_subNodes') or []: walk(s_)
            walk({'obj': g['fields'], 'ptr': 0})
            if not segs: continue
            st = res.line(None, -2000193, 'proj', r['id'])
            from .compose import crop_rect_uv
            cr = crop_rect_uv(v) if os.environ.get('RVT_MATCHLINE_CROP', '1') == '1' else None
            n_ = 0
            for a, b in segs:
                ua, ub = ((a - O) @ Mv.T)[:2], ((b - O) @ Mv.T)[:2]
                if cr is not None:
                    # matchlines are cut by the view's crop region like model lines (Revit 2023 PDF rme_basic E301: the second sketch line of
                    # matchline 590089 lies outside the Level 1 plan crop and is not printed; the first stops at the crop edge)
                    c_ = _clip_seg_rect(ua, ub, cr)
                    if c_ is None: self.stats['matchline_outside_crop'] += 1; continue
                    ua, ub = c_
                prims.append({'t': 'line', 'pts': [np.asarray(ua).tolist(), np.asarray(ub).tolist()], 'style': st, 'elem': r['id'], 'layer': 'annotation'}); n_ += 1
            self.stats['matchlines'] += n_

    def contour_ranges(self):
        """[(start, step, stop or None, subcategory)] of the ContourSpacingElem records in use (Snowdon Site 2024: primary every 10 ft,
        subcategory -2001342; secondary every 1 ft, -2001343)"""
        if getattr(self, '_contour_ranges', None) is None:
            out = []
            for r in self.f.recs('ContourSpacingElem') or []:
                fl = r.get('fields') or {}
                if str(fl.get('m_useThisRange')) not in ('1', 'True'): continue
                o = ob(fl.get('m_oRange')) or {}
                st = float(o.get('m_step') or 0)
                if st <= 0: continue
                stop = float(o.get('m_stop') or 0)
                out.append((float(o.get('m_start') or 0), st, stop if stop > (o.get('m_start') or 0) else None, self.f.eid(o.get('m_subcategoryId'))))
            out.sort(key=lambda t: -t[1])               # coarser (primary) first: a level on both draws as primary
            self._contour_ranges = out
        return self._contour_ranges

    def toposolid_type_ranges(self, eid):
        """[(start, step, stop, subcategory)] from the toposolid's ToposolidType contour cell (m_ranges + m_useRanges, one flag byte per range;
        Snowdon Site 2024: primary every 5 ft -2001081, secondary every 1 ft -2001082, both from -100 ft); a subdivision (m_hostTopoId, no type)
        takes its host's type; a type with an empty range list draws no contours; None when no type cell is found (legacy ContourSpacingElem)"""
        r = self.f.rec(eid); fl = (r or {}).get('fields') or {}
        tid = self.f.eid(fl.get('m_TypeId'))
        if tid in (None, -1):
            h = self.f.eid(fl.get('m_hostTopoId'))
            if h not in (None, -1): tid = self.f.eid(((self.f.rec(h) or {}).get('fields') or {}).get('m_TypeId'))
        t = self.f.rec(tid) if tid not in (None, -1) else None
        if not t: return None
        for c in (ob(t['fields'].get('m_cellList')) or {}).get('m_cells') or []:
            c = ob(c) or {}
            if 'm_ranges' not in c: continue
            use = bytes(c.get('m_useRanges') or b''); out = []
            for i, x in enumerate(c.get('m_ranges') or []):
                o = ob(x) or {}
                if i < len(use) and not use[i]: continue
                st = float(o.get('m_step') or 0)
                if st <= 0: continue
                a, b = float(o.get('m_start') or 0), float(o.get('m_stop') or 0)
                out.append((a, st, b if b > a else None, self.f.eid(o.get('m_subcategoryId'))))
            out.sort(key=lambda q: -q[1])
            return out
        return None

    def toposolid_contours(self, eid, ov, O, Mv, db, eps, res, prims):
        """plan contour lines of a Revit 2024 toposolid: its upward faces cut by horizontal planes at the contour ranges' elevations, hidden
        by what covers them (Revit 2024 PDF Snowdon Site A101; the toposolid's saved graphics hold no contour curves)"""
        import rvt_elemmesh as E
        T = np.asarray(E.element_mesh(self.f.g, eid).get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nn = np.linalg.norm(n, axis=1)
        T = T[(nn > 1e-12) & (n[:, 2] > 0.05 * np.maximum(nn, 1e-12))]
        if not len(T): return
        # sliver fans (a non-planar face triangulated from one vertex by the mesh reader) span the whole site: contour lines from them fan out
        # across it (A101); surveyed topo triangles are small, so drop triangles far longer than the median
        L = np.max([np.linalg.norm(T[:, i] - T[:, (i + 1) % 3], axis=1) for i in range(3)], axis=0)
        k_ = float(os.environ.get('RVT_TOPO_MAXEDGE_K', '20'))
        cap_ = float(os.environ.get('RVT_TOPO_MAXEDGE_FT', '60'))
        if k_ > 0 and len(L) > 20: lim_ = k_ * float(np.median(L)); T, L = T[L <= lim_], L[L <= lim_]
        if cap_ > 0: T = T[L <= cap_]
        if not len(T): return
        zlo, zhi = T[:, :, 2].min(), T[:, :, 2].max()
        done = set()
        rngs = self.toposolid_type_ranges(eid) if TOPO_TYPERANGES else None
        if rngs is None: rngs = self.contour_ranges()
        for start, step, stop, sub in rngs:
            k0 = int(np.ceil((zlo - start) / step - 1e-9)); k1 = int(np.floor((zhi - start) / step + 1e-9))
            if k1 - k0 > 2000: continue
            st = res.line(None, sub if sub not in (None, -1) else -2001079, 'proj', eid, ov=ov)
            segs = []
            for k in range(k0, k1 + 1):
                z = start + k * step
                if stop is not None and z > stop + 1e-9: break
                if round(z, 6) in done: continue
                done.add(round(z, 6))
                m_ = (T[:, :, 2].min(1) <= z) & (T[:, :, 2].max(1) >= z)
                if TOPO_FLATSKIP:
                    # a flat triangle lying on the contour plane is not a contour: its edges fanned out over the flat pads of Snowdon Site A101
                    # (Revit 2024 prints only where the surface crosses the plane; flat edges with a sloped neighbour still come from that neighbour)
                    m_ &= ~(np.abs(T[:, :, 2] - z) <= 1e-6).all(1)
                if m_.any(): segs += _plane_section(T[m_], np.array([0, 0, 1.0]), z)
            if not segs: continue
            S3 = np.asarray([[a, b] for a, b in segs], float).reshape(-1, 2, 3)
            uvw = (S3 - O) @ Mv.T
            vis = [(a, b) for a, b in db.visible_parts(uvw, eps) if np.hypot(*(b[:2] - a[:2])) > 1e-6]
            if vis: prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': st, 'elem': eid, 'layer': 'projection'})
            self.stats['topo_contours'] += len(vis)

    def topo_boundary(self, eid, cid, ov, O, Mv, res, prims):
        """plan views: the outline of a topography surface (edges used by one triangle of its mesh: outer boundary, sub-region and pad holes) as lines in the
        Topography style; Revit's plan shows no contours here (Residential first floor DXF C-TOPO: the site rectangle, pad / driveway / path outlines)"""
        import rvt_elemmesh as E
        m = E.element_mesh(self.f.g, eid)
        T = np.asarray(m.get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return
        key = lambda p: (round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4))
        cnt = collections.Counter(); ends = {}
        for t in T:
            for a, b in ((0, 1), (1, 2), (2, 0)):
                ka, kb = key(t[a]), key(t[b]); k = (ka, kb) if ka < kb else (kb, ka)
                cnt[k] += 1; ends[k] = (t[a], t[b])
        segs = [ends[k] for k, n in cnt.items() if n == 1]
        if not segs: return
        st = res.line(None, cid, 'proj', eid, ov=ov)
        uv = [(((np.asarray(a) - O) @ Mv.T)[:2], ((np.asarray(b) - O) @ Mv.T)[:2]) for a, b in segs]
        for pl in self._loops([(np.append(a, 0.0), np.append(b, 0.0)) for a, b in uv], 1e-4):
            P = np.asarray(pl, float)[:, :2]
            if len(P) > 1: prims.append({'t': 'line', 'pts': P.tolist(), 'style': st, 'elem': eid, 'layer': 'projection'})
        self.stats['topo_boundary'] += 1

    def topo_poche(self, eid, cid, ov, O, Mv, cut_w, scale, res, prims, crop=None, shaded=False):
        """topography cut by a section: the surface mesh (reader polymesh) meets the cut plane in a profile; Revit fills below it down to
        the poche base with the site material's cut pattern (SiteSettings poche base not decoded: 30 ft below the lowest profile point,
        the viewport crop cuts it). Returns the poche loops (added to the hidden-line caps)."""
        import rvt_elemmesh as E
        m = E.element_mesh(self.f.g, eid)                       # the reader adapter's saved-graphics index (one per file)
        T = np.asarray(m.get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return []
        uvw = (T - O) @ Mv.T
        segs = _plane_section(uvw, np.array([0, 0, 1.0]), cut_w)
        if not segs: return []
        loops = []
        st = res.line(None, cid, 'cut', eid, ov=ov)
        mats = self.materials()
        mid = next((k for k, v in mats.items() if 'earth' in str(v.get('name', '')).lower()), None)
        cp = (mats.get(mid) or {}).get('cut_pattern') or {}
        for pl in self._loops(segs, 1e-5):
            P = np.asarray(pl, float)[:, :2]
            if len(P) < 2: continue
            if P[0, 0] > P[-1, 0]: P = P[::-1]
            base = P[:, 1].min() - 30.0
            if crop is not None:                                    # poche stops at the crop region (also bounds hatch size on big surfaces)
                P = _clip_polyline_u(P, crop[0] - 1, crop[2] + 1) if len(P) > 2 else P
                if len(P) < 2: continue
                base = max(base, crop[1] - 1)
            loop = P.tolist() + [[P[-1, 0], base], [P[0, 0], base], P[0].tolist()]
            loops.append(loop)
            prims.append({'t': 'line', 'pts': P.tolist(), 'style': st, 'elem': eid, 'layer': 'cut'})
            mc_ = (mats.get(mid) or {}).get('color')
            if shaded and isinstance(mc_, list) and os.environ.get('RVT_TOPO_SHADED_FILL', '1') == '1':
                # shaded section / elevation: the earth poche is filled with the cut material's shading colour under its cut pattern
                # (Revit 2020 image export, Commercial A-03 elevations: Earth (97,75,62) band below grade; we drew the pattern on white)
                prims.append({'t': 'fill', 'loops': [loop], 'color': list(mc_)[:3], 'elem': eid, 'layer': 'cut_fill'})
                self.stats['topo_shaded_fill'] += 1
            pat = self.doc['fill_patterns'].get(cp.get('id')) if cp.get('id') is not None else None
            if pat:
                reg = patterns.region([loop])
                if reg is not None and not pat.get('solid'):
                    prims.append({'t': 'segs', 'segs': patterns.hatch(reg, pat, scale), 'style': {'w': _hatch_w(self.doc, scale), 'rgb': cp.get('color') or [0, 0, 0], 'dash': None}, 'elem': eid, 'layer': 'cut_fill'})
        self.stats['topo_poche'] += len(loops)
        return [loops]

    def color_schema(self, v):
        """{param value: (rgb, pattern id)} of the colour scheme applied to rooms in view v (DBView.m_pColorFillSchemaSetting
        m_categoryToSchema -> ColorFillSchema.m_colorFillArr; entries keyed by the parameter's stored value), or None"""
        r = self.f.rec(v['id'])
        st = ob_((r or {'fields': {}})['fields'].get('m_pColorFillSchemaSetting')) or {}
        for e in st.get('m_categoryToSchema') or []:
            cat = e.get('first'); cat = cat - 2 ** 32 if isinstance(cat, int) and cat >= 2 ** 31 else cat
            if cat != -2000160: continue
            sch = self.f.rec(self.f.eid(e.get('second')))
            if not sch: continue
            pid = sch['fields'].get('m_paramId'); pid = self.f.eid(pid) if pid is not None else None
            if isinstance(pid, int) and pid >= 2 ** 31: pid -= 2 ** 32
            out = {}
            for it in sch['fields'].get('m_colorFillArr') or []:
                if it.get('m_bHidden') or not it.get('m_bInUse', 1) or it.get('m_isPlaceholder'): continue
                ps = it.get('m_paramStorage') or {}
                key = ob_(ps.get('m_str')) if isinstance(ob_(ps.get('m_str')), str) else (ps.get('m_str') or {}).get('m_str') if isinstance(ps.get('m_str'), dict) else ps.get('m_str')
                col = it.get('m_color') or 0
                out[key] = ([col & 255, (col >> 8) & 255, (col >> 16) & 255], self.f.eid(it.get('m_fillPatternId')))
            return {'param': pid, 'entries': out}
        return None

    def _opening_boxes(self, elems, O, Mv):
        """{host wall id: [(lo, hi) boxes in view coordinates]} of the doors / windows hosted by each wall (m_hostId)"""
        boxes = {}
        for e in elems:
            inf = self.vis.info.info.get(e) or {}
            if inf.get('cls') != 'FamilyInstance' or inf.get('cat') not in (-2000023, -2000014): continue
            r = self.f.rec(e)
            hid = self.f.eid(r['fields'].get('m_hostId')) if r else None
            bb = self.vis.info.bbox(e)
            if hid in (None, INVALID) or bb is None: continue
            lo, hi = np.asarray(bb[0], float), np.asarray(bb[1], float)
            C = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            Q = (C - O) @ Mv.T
            boxes.setdefault(hid, []).append((Q.min(0), Q.max(0)))
        return boxes

    def _carve_tris(self, T, bxs):
        """door / window openings are not part of the saved wall solids: cut the projected box of every hosted opening out of the wall's view-facing
        (constant depth) triangles whose depth lies inside the box, so sections and elevations see through the opening"""
        from shapely.geometry import Polygon, box as sbox
        import mapbox_earcut as earcut
        out = []; keep = np.ones(len(T), bool)
        for lo, hi in bxs:
            if os.environ.get('RVT_CARVE_SEQ', '1') == '1' and out:       # the pieces left by the previous openings are cut by this one too (a wall face with several windows lost every opening but the first: Residential north windows' lower sashes hidden)
                T = np.concatenate([T[keep]] + out); keep = np.ones(len(T), bool); out = []
            tmin = T[:, :, :2].min(1); tmax = T[:, :, :2].max(1); wm = T[:, :, 2].mean(1)
            cand = np.where(keep & (tmax[:, 0] > lo[0]) & (tmin[:, 0] < hi[0]) & (tmax[:, 1] > lo[1]) & (tmin[:, 1] < hi[1]) & (wm > lo[2] - 0.08) & (wm < hi[2] + 0.08))[0]
            rect = sbox(lo[0], lo[1], hi[0], hi[1])
            for i in cand:
                t = T[i]
                if np.ptp(t[:, 2]) > 0.02: continue
                pg = Polygon(t[:, :2])
                if pg.area < 1e-9: continue
                d = pg.difference(rect)
                if d.equals(pg): continue
                keep[i] = False
                for g in getattr(d, 'geoms', [d]):
                    if g.geom_type != 'Polygon' or g.area < 1e-9: continue
                    rings = [list(g.exterior.coords)[:-1]] + [list(q.coords)[:-1] for q in g.interiors]
                    verts = np.array([q for r_ in rings for q in r_], float); ends = np.cumsum([len(r_) for r_ in rings]).astype(np.uint32)
                    idx = earcut.triangulate_float64(verts, ends).reshape(-1, 3)
                    tt = np.zeros((len(idx), 3, 3)); tt[:, :, :2] = verts[idx]; tt[:, :, 2] = float(t[:, 2].mean())
                    out.append(tt)
        return np.concatenate([T[keep]] + out) if out else T[keep]

    def _rebar3d_occ_year(self):
        """3D rebar occlusion is a Revit 2021+ behaviour: the same rst_basic data (no cell lists 'Structure (Complete)') prints every bar in the
        Revit 2020 PNG export (S001 R .912 with bars, .815 hidden) and none in the 2022 / 2023 PDFs (P .809 -> .904 hidden). 2021 untested
        (no 2021 rst oracle); RVT_REBAR3D_OCC_MINYEAR overrides the first year"""
        if not hasattr(self, '_file_year_'):
            from .gcsched import file_year
            self._file_year_ = file_year(getattr(self.f, 'fn', None) or '')
        return self._file_year_ is None or self._file_year_ >= int(os.environ.get('RVT_REBAR3D_OCC_MINYEAR', '2021'))

    def _rebar_unobscured(self, eid, v):
        """the view is in one of the bar set's cell m_detailViewIds lists (Revit 'View Visibility States: view unobscured')"""
        c = self.__dict__.setdefault('_rebar_unobs', {})
        if eid not in c:
            ids = set()
            try:
                cl = (self.f.rec(eid) or {'fields': {}})['fields'].get('m_cellList')
                cl = cl.get('obj') if isinstance(cl, dict) and 'obj' in cl else cl
                for cell in (cl or {}).get('m_cells') or []:
                    cell = cell.get('obj') if isinstance(cell, dict) and 'obj' in cell else cell
                    ids.update(int(x) for x in re.findall(r'EID\((\d+)\)', str((cell or {}).get('m_detailViewIds') or [])))
            except Exception: ids = None
            c[eid] = ids
        return c[eid] is None or int(v['id']) in c[eid]

    def _rebar_plan_visible(self, eid, v):
        rg = v['range']; bb = self.vis.info.bbox(eid)
        if bb is None or rg.get('cut') is None: return True
        if bb[1][2] >= rg['cut'] - 1e-6: return True
        if ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') == 1: return True      # wireframe plans show every bar (rst basic Level Lower), hidden-line plans hide the sets under the cut behind the concrete
        c = self.__dict__.setdefault('_rebar_views', {})
        if eid not in c:
            ids = set()
            try:
                cl = (self.f.rec(eid) or {'fields': {}})['fields'].get('m_cellList')
                cl = cl.get('obj') if isinstance(cl, dict) and 'obj' in cl else cl
                for cell in (cl or {}).get('m_cells') or []:
                    cell = cell.get('obj') if isinstance(cell, dict) and 'obj' in cell else cell
                    for k in ('m_detailViewIds', 'm_showSolidViewIds'):
                        ids.update(int(x) for x in re.findall(r'EID\((\d+)\)', str((cell or {}).get(k) or [])))
            except Exception: ids = None
            c[eid] = ids
        return c[eid] is None or int(v['id']) in c[eid]

    def rebar_bars(self, eid, curves):
        """every bar of a Rebar set / area-path reinforcement bar set as its centre-line polylines (reader: rvt_rebar.rebar_centerlines; the saved graphics of
        these elements are only the bounding diagonal of the set)"""
        import rvt_rebar
        res = rvt_rebar.rebar_centerlines(self.f.fn, eid)
        if not res or not res.get('bars'): return None
        gs = curves[0].get('gs') if curves else None
        out = []
        for bar in res['bars']:
            for cv in bar:
                if cv['type'] == 'line': pts = np.array([cv['p0'], cv['p1']], float)
                else:
                    C = np.asarray(cv['center'], float); X = np.asarray(cv['xvec'], float); Y = np.asarray(cv['yvec'], float); r = cv['radius']
                    th = np.linspace(cv['t0'], cv['t1'], 9)
                    pts = np.array([C + r * (math.cos(t) * X + math.sin(t) * Y) for t in th])
                out.append({'pts': pts, 'gs': gs})
        return out

    def _label_param_ids(self):
        c = self.__dict__.get('_lblp')
        if c is None:
            c = self._lblp = set()
            for r in self.f.recs('ParamElemFamily'):
                d = (ob_(r['fields'].get('m_pParamDef')) or {})
                if d.get('m_caption') == 'Label': c.add(r['id'])
        return c

    def family_label(self, eid, O, Mv, scale):
        """family text label bound to the string parameter 'Label' ('REF.', 'DW' of appliances): the label element is not in the saved symbol graphics;
        Revit draws it 3/32\" Arial centred on the symbol's bounding box (2020 Residential plan 32 DXF A-ANNO-NOTE)"""
        ids = self._label_param_ids()
        if not ids: return []
        r = self.f.rec(eid)
        fl = r['fields']; sym = self.f.eid(fl.get('m_masterSymbolId'))
        if sym in (None, 4294967295): return []
        txt = None
        for rec in (self.f.rec(sym), self.f.rec(self.f.eid((self.f.rec(sym) or {'fields': {}})['fields'].get('m_familyId'))) if False else None):
            if not rec: continue
            for k, val in self.tags.fam_values(rec).items():
                if int(k) in ids and isinstance(val, str) and val.strip(): txt = val.strip(); break
            if txt: break
        if not txt: return []
        gb = (self.f.g.res.get(sym) or {}).get('bbox')
        trf = (ob_(fl.get('m_pInstanceInfo')) or {}).get('m_Trf') or {}
        if not gb or not trf.get('m_3x3'): return []
        M = np.asarray(trf['m_3x3'], float); o = np.asarray(trf['m_or'], float)
        ctr = o + M @ ((np.asarray(gb[0], float) + np.asarray(gb[1], float)) / 2)
        uv = ((ctr - O) @ Mv.T)[:2]
        font = self.doc['fonts'].get(next(iter(self.doc['fonts']), None)) or {}
        return [{'t': 'text', 'text': txt, 'origin': uv.tolist(), 'x': [1.0, 0.0], 'size': 3 / 32 / 12 * scale, 'font': 'Arial', 'halign': 1, 'valign': 1,
                 'anchor': True, 'elem': eid, 'layer': 'text'}]

    P_STAIR_UP, P_STAIR_DOWN = -1007272, -1007275

    def legacy_stairs_text(self, eid, v, O, Mv, scale):
        """sketch stairs (class Stairs, no StairsPathElement): the 'Up' text centred on the bottom riser in the bottom level's plan, the 'Down' text
        centred on the top riser in the top level's plan (Revit 2022 PDF rme_basic 584026: 3 'AUF' + 5 'AB', one per stair, riser midpoints to 0.001 ft)"""
        fl = self.f.rec(eid, 'Stairs')['fields']; lvl = v.get('level')
        if lvl in (None, -1, INVALID): return []
        vals = {}
        for q in (ob_(fl.get('m_pParamValueSetAString')) or {}).get('m_paramSet') or []:
            k = int(self.f.eid(q.get('m_paramId'))); vals[k - 2 ** 32 if k > 2 ** 31 else k] = q.get('m_value')
        sym = self.f.rec(self.f.eid(fl.get('m_stairsSymbolId')))['fields']
        la = ob_((self.f.rec(self.f.eid(fl.get('m_stairsAttrId'))) or {'fields': {}})['fields'].get('m_pLineAndTextAttr')) or {}
        font = self.doc['fonts'].get(self.f.eid(la.get('m_fontId'))) or {}
        out = []
        for lv_k, seg_k, off_k, pid in (('m_bottomId', 'm_botRiserSegIds', 'm_upOffset', self.P_STAIR_UP), ('m_topId', 'm_topRiserSegIds', 'm_downOffset', self.P_STAIR_DOWN)):
            txt = vals.get(pid)
            if not txt or self.f.eid(fl.get(lv_k)) != lvl: continue
            P = []
            def ends(o, d=0):
                if d > 8: return
                if isinstance(o, dict):
                    if 'm_origin' in o and 'm_endParams' in o and 'm_dirVec' in o:
                        a = np.asarray(o['m_origin'], float); dd = np.asarray(o['m_dirVec'], float); P.extend(a + dd * t for t in o['m_endParams'])
                    for x in o.values(): ends(x, d + 1)
                elif isinstance(o, list):
                    for x in o[:50]: ends(x, d + 1)
            for sg in sym.get(seg_k) or []: ends((self.f.rec(self.f.eid(sg)) or {}).get('fields'))
            if not P: continue
            m = np.mean(P, 0) + np.asarray(fl.get(off_k) or [0, 0, 0], float)
            uv_ = ((m - O) @ Mv.T)[:2]; sz_ = (font.get('size') or 3 / 32 / 12) * scale
            # Revit prints the text just above its riser on the sheet whatever the stair direction: baseline 4.3 pt over the riser at 10 pt
            # (rme_basic 2022 E201 all 8 'AUF' / 'AB', ours middle-aligned 7.7 pt lower = 0.77 em; RVT_STAIR_TEXT_UP, em of the PDF size)
            if os.environ.get('RVT_STAIR_TEXT_UP', '1') == '1': uv_ = uv_ + np.array([0.0, STAIR_TEXT_UP * sz_ / 0.72])
            out.append({'t': 'text', 'text': txt, 'origin': uv_.tolist(), 'x': [1.0, 0.0], 'size': sz_, 'font': font.get('name') or 'Arial',
                        'halign': 1, 'valign': 1, 'anchor': True, 'elem': eid, 'layer': 'text'})
        return out

    def stairs_path_text(self, eid, O, Mv, scale, v):
        """'UP' at the start riser of a run that starts at the view's level, 'DN' at the end riser of a run that ends there: baseline-left text at the
        riser midpoint + (-3/16\", +0.047\") x scale + the path's text offset (2020 Residential plan 32: all four DN, Commercial plan 32 UP, DXF S-STRS-IDEN)"""
        if v['kind'] != 'plan': return []
        r = self.f.rec(eid, 'StairsPathElement'); fl = r['fields']
        lk = ob_(fl.get('m_stairsLinkElementId')) or {}; sid = self.f.eid(lk.get('m_linkInstOrHostId'))
        out = []
        typ = self.f.rec(self.f.eid(fl.get('m_typeId')))
        la = ob_((typ['fields'] if typ else {}).get('m_pLineAndTextAttr')) or {}
        font = self.doc['fonts'].get(self.f.eid(la.get('m_fontId'))) or {}
        size = (font.get('size') or 3 / 32 / 12) * scale
        for run in self.f.recs('StairsRun'):
            rf = run['fields']
            if self.f.eid(rf.get('m_stairsId')) != sid: continue
            def mid(c):
                o = ob_(rf[c]); a = np.asarray(o['m_origin'], float); d = np.asarray(o['m_dirVec'], float); t0, t1 = o['m_endParams']
                return (a + d * (t0 + t1) / 2)
            bot, top = rf.get('m_bottomElevation'), rf.get('m_topElevation')
            for key, txt_k, show_k, which, off_k in (('m_oStartRiser', 'm_upText', 'm_showUpText', 'bot', 'm_upTextOffset'), ('m_oEndRiser', 'm_downText', 'm_showDownText', 'top', 'm_downTextOffset')):
                lvl = bot if which == 'bot' else top
                if not fl.get(show_k) or lvl is None or abs(float(lvl) - float(self.level_elevation(v, O))) > 0.05 or not fl.get(txt_k): continue
                off = np.asarray((ob_(fl.get(off_k)) or {}).get('m_xyz') or [0, 0, 0], float)
                p = mid(key) + off + np.array([-3 / 16 / 12 * scale, 0.047 / 12 * scale, 0.0])
                uv = ((p - O) @ Mv.T)[:2]
                out.append({'t': 'text', 'text': fl[txt_k], 'origin': uv.tolist(), 'x': [1.0, 0.0], 'size': size, 'font': font.get('name') or 'Arial', 'halign': 0, 'valign': 2,
                            'anchor': True, 'elem': eid, 'layer': 'text'})
        return out

    def level_elevation(self, v, O):
        return O[2]

    def line_load(self, eid, v, O, Mv, scale, res, cat):
        """structural line / area load in a plan view (rst basic DXF S-LOAD-*): a vertical force is a circle (r = 1.5875 mm paper) with an inscribed X, repeated every 10 mm of paper
        along the 3D length of the load line (line load: the host beam's analytical curve; area load: each straight edge of its boundary sketch), ends included
        (count = round(length / (10 mm * scale))); symbols above the view range top are not drawn (nothing is clipped below the bottom)"""
        if v['kind'] != 'plan': return []
        r = self.f.rec(eid); fl = r['fields']
        fz = fl['m_force_1']['m_xyz']
        if abs(fz[2]) < 1e-9 or max(abs(fz[0]), abs(fz[1])) > abs(fz[2]): return []
        curves = []
        if r['class'] == 'LineLoad':
            h = self.f.eid(fl['m_oPick']['obj']['m_elemPicks'][0]['m_elemId'])
            a = self.f.rec(h)['fields']
            if 'm_oCurve' in a: curves = [ob_(a['m_oCurve'])]          # 2023+: the pick names the AnalyticalMember, its curve is m_oCurve
            else:
                own = self.f.rec(self.f.eid(a['m_ownerElementId']))
                curves = [ob_(ob_(own['fields']['m_pCurveDriver'])['m_pCrv'])]
        else:
            if (v.get('range') or {}).get('top') is not None and fl['m_planeOrigin'][2] > v['range']['top'] + 1e-3: return []      # the load plane above the view range top (rst basic Level Lower: Revit draws 2 of the 3 area loads)
            sk = self.f.rec(self.f.eid(fl['m_sketchId']))
            curves = [ob_(c) for c in sk['fields'].get('m_absorbedCurves') or []]
        mm = 1 / 304.8
        rad = 1.5875 * scale * mm; q = rad / math.sqrt(2)
        st = res.line(None, cat, 'proj', eid)
        rg_ = v.get('range') if (v.get('range') or {}).get('top') is not None else None
        out = []
        for c in curves:
            if 'm_dirVec' not in c or 'm_endParams' not in c or 'm_origin' not in c: continue
            orr = np.asarray(c['m_origin'], float); d = np.asarray(c['m_dirVec'], float); t0, t1 = c['m_endParams']
            L = t1 - t0
            n = max(1, int(round(L / (10 * scale * mm))))
            for k in range(n + 1):
                P = orr + d * (t0 + L * k / n)
                if rg_ and P[2] > rg_['top'] + 1e-3: continue
                u, w = ((P - O) @ Mv.T)[:2]
                out.append({'t': 'line', 'pts': [[u - q, w - q], [u + q, w + q]], 'style': st, 'elem': eid, 'layer': 'projection'})
                out.append({'t': 'line', 'pts': [[u - q, w + q], [u + q, w - q]], 'style': st, 'elem': eid, 'layer': 'projection'})
                ring = [[u + rad * math.cos(2 * math.pi * i / 24), w + rad * math.sin(2 * math.pi * i / 24)] for i in range(25)]
                out.append({'t': 'line', 'pts': ring, 'style': st, 'elem': eid, 'layer': 'projection'})
        self.stats['line_loads'] += 1
        return out

    def property_line(self, eid, O, Mv, res, v):
        """property line segment (site plans): its GLine / GArc curve in the 'Property Lines' category style (dash-dot pattern, pen 8)"""
        if v['kind'] != 'plan' or -2001265 in self.vis.hidden_categories(self.vis.effective(v))[0]: return []
        r = self.f.rec(eid, 'PropertyLineSegment')
        c = r['fields'].get('m_curve') if r else None
        if not c: return []
        cls = self.f.tagname(c.get('ptr')); o = ob_(c)
        if cls == 'GLine':
            orr = np.asarray(o['m_origin'], float); d = np.asarray(o['m_dirVec'], float); t0, t1 = o['m_endParams']
            P = np.array([orr + d * t0, orr + d * t1])
        elif cls == 'GArc':
            from .gfx import arc_pts
            t0, t1 = o['m_endParams']
            P = np.asarray(arc_pts(o['m_center'], o['m_radius'], o['m_xVec'], o['m_yVec'], t0, t1), float)
        else: return []
        pts = ((P - O) @ Mv.T)[:, :2]
        st = res.line(None, -2001265, 'proj', eid)
        return [{'t': 'line', 'pts': pts.tolist(), 'style': st, 'elem': eid, 'layer': 'projection'}]

    def color_legend(self, eid, v, O, Mv, scale):
        """colour scheme legend (ColorFillLegend): title above the origin (top-left of the first row), one row per scheme entry in alphabetical order:
        3/8\" swatch + text 1/10\" right of it, rows 1/8\" apart (2020 Commercial plan 32 DXF G-ANNO-LEGN: swatch 36 in, pitch 48 in at 1:96)"""
        r = self.f.rec(eid, 'ColorFillLegend')
        sch = None
        for e in (ob_((self.f.rec(v['id']) or {'fields': {}})['fields'].get('m_pColorFillSchemaSetting')) or {}).get('m_categoryToSchema') or []:
            sch = self.f.rec(self.f.eid(e.get('second')))
            cat = e.get('first'); cat = cat - 2 ** 32 if isinstance(cat, int) and cat >= 2 ** 31 else cat
            if self.f.eid(r['fields'].get('m_idSchemeCategory')) in (cat, cat + 2 ** 32): break
        if not sch: return []
        sym = self.f.rec(self.f.eid(r['fields'].get('m_symbolId')))
        sf = sym['fields'] if sym else {}
        la = ob_(sf.get('m_oLineAndTextAttr')) or {}; tla = ob_(sf.get('m_oTitleLineAndTextAttr')) or {}
        font = self.doc['fonts'].get(self.f.eid(la.get('m_fontId'))) or {}; tfont = self.doc['fonts'].get(self.f.eid(tla.get('m_fontId'))) or {}
        size = (font.get('size') or 3 / 16 / 12) * scale; tsize = (tfont.get('size') or size / scale * 1.5) * scale
        sw = 3 / 8 / 12 * scale; gap = 1 / 8 / 12 * scale; tx = 0.1 / 12 * scale
        o = ((np.asarray(r['fields']['m_origin'], float) - O) @ Mv.T)[:2]
        wid = (ob_(r['fields'].get('m_oLayout')) or {}).get('m_columnWidths', [2 / 12])[0] * scale
        from .annot import Tags
        ents = []
        for it in sch['fields'].get('m_colorFillArr') or []:
            if it.get('m_bHidden') or not it.get('m_bInUse', 1) or it.get('m_isPlaceholder'): continue
            ps = it.get('m_paramStorage') or {}
            key = ps.get('m_str')
            if isinstance(key, dict): key = (ob_(key) or key).get('m_str') if 'obj' in key else key.get('m_str')
            name = it.get('m_caption') if not it.get('m_bDefaultCaption', 1) and it.get('m_caption') else key
            col = it.get('m_color') or 0
            if name: ents.append((str(name), [col & 255, (col >> 8) & 255, (col >> 16) & 255]))
        ents.sort(key=lambda x: x[0].lower())
        cid = self.f.eid(r['fields'].get('m_idSchemeCategory')); cid = cid - 2 ** 32 if cid >= 2 ** 31 else cid
        out = [{'t': 'text', 'text': {-2000160: 'Room Legend', -2003600: 'Space Legend'}.get(cid, 'Legend'),
                'origin': [o[0], o[1] + 0.0489 * scale], 'x': [1.0, 0.0], 'size': tsize, 'font': tfont.get('name') or 'Arial', 'halign': 0, 'valign': 0, 'anchor': True, 'elem': eid, 'layer': 'text'}]
        top = o[1]; line = {'w': 0.0762, 'rgb': [0, 0, 0], 'dash': None, 'pen': 1, 'halftone': False}
        for name, rgb in ents:
            txt = wrap_text(name, max(wid - sw - 2 * tx, 0.01), size / 0.72, font.get('name') or 'Arial')
            n = txt.count('\n') + 1
            rh = max(sw, n * size / 0.72 * 1.24)
            sq = [[o[0], top], [o[0] + sw, top], [o[0] + sw, top - sw], [o[0], top - sw], [o[0], top]]
            out.append({'t': 'fill', 'loops': [sq], 'color': rgb, 'elem': eid, 'layer': 'annotation_fill'})
            out.append({'t': 'line', 'pts': sq, 'style': line, 'elem': eid, 'layer': 'annotation'})
            out.append({'t': 'text', 'text': txt, 'origin': [o[0] + sw + tx, top - rh / 2 if n > 1 else top - sw / 2], 'x': [1.0, 0.0], 'size': size, 'font': font.get('name') or 'Arial',
                        'halign': 0, 'valign': 1, 'anchor': True, 'elem': eid, 'layer': 'text'})
            top -= rh + gap
        return out

    def room_fill(self, eid, v, O, Mv, wc):
        """room colour fill: the room's floor outline (lowest planar face of its volume) in the colour scheme's colour for its parameter value"""
        if (self.vis.info.info.get(eid) or {}).get('cat') == -2001024:
            hit = self._load_area_fill(eid, v)                  # Revit 2024 electrical load area: coloured by its area based loads' filter overrides
        else:
            if not hasattr(self, '_cs'): self._cs = {}
            if v['id'] not in self._cs: self._cs[v['id']] = self.color_schema(v)
            cs = self._cs[v['id']]
            if not cs: return []
            raw = self._tags_for_params().raw_params(eid)
            val = raw.get(cs['param'])
            hit = cs['entries'].get(val)
        if not hit: return []
        import rvt_elemmesh as E
        m = E.element_mesh(self.f.g, eid); T = np.asarray(m.get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return []
        low = T[:, :, 2].min()
        flat = T[(np.abs(T[:, :, 2] - low) < 1e-3).all(1)]
        if not len(flat): return []
        uv = ((flat - O) @ Mv.T)[:, :, :2]
        loops = [t.tolist() + [t[0].tolist()] for t in uv]
        reg = patterns.region(loops)
        if reg is None: return []
        from shapely.ops import unary_union
        polys = unary_union([patterns.region([l]) for l in loops if patterns.region([l]) is not None])
        out = []
        for poly in getattr(polys, 'geoms', [polys]):
            if poly.geom_type != 'Polygon' or poly.is_empty: continue
            out.append({'t': 'fill', 'loops': [list(map(list, poly.exterior.coords))] + [list(map(list, r.coords)) for r in poly.interiors], 'color': hit[0], 'elem': eid, 'layer': 'room_fill'})
            if (self.vis.info.info.get(eid) or {}).get('cat') == -2001024:
                # Revit outlines a filled load area in thin black (0.24 pt) over its fill; the magenta boundary curves lie under the fill
                for ring in [poly.exterior] + list(poly.interiors):
                    out.append({'t': 'line', 'pts': [list(q) for q in ring.coords], 'style': {'w': 0.085, 'rgb': [0, 0, 0], 'dash': None}, 'elem': eid, 'layer': 'room_fill'})
        return out

    def load_area_outline(self, eid, O, Mv, res):
        """electrical load area in a 3D view: the outline of its floor (lowest flat faces of the volume) as one heavy line per ring, hiding nothing and
        hidden by nothing (Revit 2024 PDF Snowdon Electrical E000 cover 3D: translucent cyan areas with 1.8 pt outlines at each level; the 8 ft
        volume's top and vertical edges are not drawn)"""
        import rvt_elemmesh as E
        from shapely.ops import unary_union
        m = E.element_mesh(self.f.g, eid); T = np.asarray(m.get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return []
        low = T[:, :, 2].min(); flat = T[(np.abs(T[:, :, 2] - low) < 1e-3).all(1)]
        if not len(flat): return []
        pg = unary_union([patterns.region([t[:, :2].tolist() + [t[0, :2].tolist()]]) for t in flat if patterns.region([t[:, :2].tolist() + [t[0, :2].tolist()]]) is not None]).buffer(1e-6, join_style=2).buffer(-1e-6, join_style=2).simplify(1e-6)
        st = dict(res.line(None, -2001024, 'proj', eid), w=float(os.environ.get('RVT_LOAD_AREA_W', '0.635')))
        out = []
        for g in getattr(pg, 'geoms', [pg]):
            if g.geom_type != 'Polygon' or g.is_empty: continue
            for ring in [g.exterior] + list(g.interiors):
                P = np.array([[x, y, low] for x, y in ring.coords], float)
                out.append({'t': 'line', 'pts': ((P - O) @ np.asarray(Mv, float).T)[:, :2].tolist(), 'style': st, 'elem': eid, 'layer': 'projection'})
        self.stats['load_area_3d'] += 1
        return out

    def _load_boundaries_under(self, prims):
        """<Area Based Load Boundary> curves go under the load area fills (Revit's PDF keeps them only where no filled load area covers them)"""
        if not self.stats.get('load_area_fill') or os.environ.get('RVT_LOAD_AREA_FILL', '1') != '1': return
        for p in prims:
            if p.get('layer') == 'symbolic' and (self.vis.info.info.get(p.get('elem')) or {}).get('cat') == -2001033: p['layer'] = 'underlay'

    def _load_area_fill(self, eid, v):
        """(rgb, pattern id) of an electrical load area (RoomElem, category Electrical Load Areas) in plan view v: the solid projection
        fill override of the first view filter that matches one of its area based loads (ZoneElement, Electrical Analytical Loads,
        cell m_areaBasedLoadIds). Snowdon Electrical 2024 'Power Distribution Design' plans: residential green, commercial blue,
        circulation tan. None when no filter gives a solid fill."""
        if os.environ.get('RVT_LOAD_AREA_FILL', '1') != '1': return None
        import re as _re
        r = self.f.rec(eid)
        loads = [int(x) for x in _re.findall(r"'m_areaBasedLoadIds': \[([^\]]*)\]", str((r or {'fields': {}})['fields'].get('m_cellList')))[:1] for x in _re.findall(r'\d+', x)] if r else []
        ev = self.vis.effective(v)
        if not ev.get('filters'): return None
        for lid in loads[::-1]:                                   # several loads on one area: the later one is drawn on top (Snowdon L3/L4 corridor 1646260: residential + circulation -> circulation tan)
            _, ovs = self.fe.view_filters(ev, lid, -2001020, (self.doc['categories'].get(-2001020) or {}).get('parent', INVALID))
            for ov in ovs:
                if ov.get('surf_fg_visible') is False: continue
                pat = self.doc['fill_patterns'].get(ov.get('surf_fg_pattern')) if ov.get('surf_fg_pattern') not in (None, -1) else None
                if pat and pat.get('solid') and isinstance(ov.get('surf_fg_color'), list):
                    self.stats['load_area_fill'] += 1
                    return (list(ov['surf_fg_color'])[:3], ov.get('surf_fg_pattern'))
        return None

    def _tags_for_params(self):
        if getattr(self, '_tg', None) is None:
            from .annot import Tags
            self._tg = Tags(self)
        return self._tg

    def wall_layers(self, eid, loops, Mv, scale, res, ov, prims, st, cid=-2000011):
        if self._wall_layers(eid, loops, Mv, scale, res, ov, prims, st, cid) is not False or cid == -2000011: return
        # roofs / floors whose cut is a chevron or a stepped slab (Commercial typ. canopy: slope, flat top, slope): split at the vertices where the top boundary
        # turns and layer every piece on its own (Revit draws the layer lines in all of them)
        try:
            from shapely.geometry import Polygon, box
            pg = Polygon([q[:2] for q in loops[0]])
            if not pg.is_valid or len(loops) != 1: return
            C = np.asarray(pg.exterior.coords)[:-1]; n = len(C); xs = set()
            for i in range(n):
                a, b, c = C[i - 1], C[i], C[(i + 1) % n]
                u, w = b - a, c - b
                if abs(u[0]) < 1e-6 or abs(w[0]) < 1e-6: continue
                if abs(math.atan2(u[1], u[0]) - math.atan2(w[1], w[0])) > math.radians(5): xs.add(round(float(b[0]), 4))
            xs = sorted(xs)
            if len(xs) < 2: return
            xs = [C[:, 0].min() - 1] + xs + [C[:, 0].max() + 1]
            for x0, x1 in zip(xs[:-1], xs[1:]):
                pc = pg.intersection(box(x0, C[:, 1].min() - 1, x1, C[:, 1].max() + 1))
                for g in getattr(pc, 'geoms', [pc]):
                    if g.geom_type == 'Polygon' and g.area > 1e-6:
                        self._wall_layers(eid, [[list(q) for q in g.exterior.coords]], Mv, scale, res, ov, prims, st, cid)
        except Exception: self.stats['layer_split_error'] += 1

    def _wall_layers(self, eid, loops, Mv, scale, res, ov, prims, st, cid=-2000011):
        """compound wall cut: strips of the cut region along the wall normal, one per layer of the wall type
        (CompoundStructure m_layers: width, material; exterior first = the side the wall's orientation points to, m_isFlipped swaps it),
        hatched with the layer material's cut pattern and separated by thin lines. Only straight cut regions (rectangular loops)."""
        r = self.f.rec(eid)
        if not r: return
        slab = cid != -2000011           # floors and roofs: layers listed from the top (exterior) down
        t = self.f.rec(self.f.eid(r['fields'].get('m_WallAttributesId' if not slab else 'm_roofAttributesId' if cid == -2000035 else 'm_floorAttributesId')))
        cs = ob_(t['fields'].get('m_pCompoundStructure')) if t else None
        layers = [ob_(x) for x in (cs or {}).get('m_layers') or []]
        layers = [l for l in layers if (l.get('m_layerWidth') or 0) > 1e-6]
        if len(layers) < 2: return
        P = np.asarray([q[:2] for l in loops for q in l[:-1]], float)
        if len(P) < 4: return
        c = P.mean(0)
        # long axis = the edge direction carrying the most length (mod 180 deg): robust to notches and sloped tops, which tilt an SVD axis
        E = np.concatenate([np.diff(np.asarray([q[:2] for q in l], float), axis=0) for l in loops])
        Ln = np.linalg.norm(E, axis=1); ang = np.round(np.degrees(np.arctan2(E[:, 1], E[:, 0])) % 180.0, 1) % 180.0
        best = max(set(ang.tolist()), key=lambda a_: Ln[ang == a_].sum())
        ax = np.array([math.cos(math.radians(best)), math.sin(math.radians(best))]); nr = np.array([-ax[1], ax[0]])   # long axis, wall normal
        tot = sum(l['m_layerWidth'] for l in layers)
        d = (P - c) @ nr; lo, hi = d.min(), d.max()
        if abs((hi - lo) - tot) > 0.15 * tot + 0.02:
            # stepped / capped cut (parapet with a wider cap, footing step): the wall body is the pair of faces tot apart that carries the most boundary length
            pr = None
            if os.environ.get('RVT_WALLSTEP', '1') == '1' and not slab:
                ds = np.unique(np.round(d, 3)); best_ = 0.0
                for i_ in range(len(ds)):
                    for j_ in range(i_ + 1, len(ds)):
                        if abs((ds[j_] - ds[i_]) - tot) > 0.02 * tot + 0.005: continue
                        sc_ = 0.0
                        for l_ in loops:
                            Lq = np.asarray([q[:2] for q in l_], float)
                            for a_, b_ in zip(Lq[:-1], Lq[1:]):
                                dm = float((((a_ + b_) / 2) - c) @ nr); dd = float(abs(((b_ - a_) @ ax)))
                                if abs(dm - ds[i_]) < 0.01 or abs(dm - ds[j_]) < 0.01: sc_ += dd
                        if sc_ > best_: best_ = sc_; pr = (float(ds[i_]), float(ds[j_]))
            if pr is None: return False       # not a plain straight cut of this wall type
            lo, hi = pr; self.stats['wall_layers_stepped'] += 1
        # which side is the exterior: wall orientation vs view: use the wall's world normal from its curve driver is not decoded yet;
        # layer 0 (exterior) on the side away from the building = the side with lower |view-depth| of the wall centre... fall back: +nr
        flip = bool(r['fields'].get('m_isFlipped'))
        if not slab:
            # exterior (layer 0) = left of the location line direction (Revit draws walls left to right: exterior on top), m_isFlipped = right;
            # layers run from lo to hi along nr, so layer 0 sits at lo when the exterior side points to -nr
            try:
                cd = ob_(r['fields'].get('m_pCurveDriver')) or {}
                dv = ob_(cd.get('m_pCrv'))['m_dirVec']
                dw = np.asarray(dv, float)
                if cd.get('m_flip'): dw = -dw
                ext = np.array([-dw[1], dw[0], 0.0]) * (-1.0 if flip else 1.0)
                ev_ = (Mv @ ext)[:2]
                if np.linalg.norm(ev_) > 1e-3:
                    order = layers if float(ev_ @ nr) < 0 else layers[::-1]
                    flip = None
            except Exception:
                pass
        if flip is not None: order = layers if not flip else layers[::-1]
        if slab:
            if nr[1] < 0: nr = -nr; d = (P - c) @ nr; lo, hi = d.min(), d.max()
            order = layers[::-1]                  # edges run from the bottom (lo) up, so the bottom layer first
        edges = [lo]
        for l in order: edges.append(edges[-1] + l['m_layerWidth'] * (hi - lo) / tot)
        mats = self.materials(); reg = patterns.region([l for l in loops if len(l) > 3])
        if reg is None: return
        self._wl_done = True
        from shapely.geometry import box, Polygon
        from shapely import affinity
        for i, l in enumerate(order):
            m = mats.get(self.f.eid(l.get('m_materialId'))) or {}
            if not m and os.environ.get('RVT_COMPOUND_CUTFILL', '0') == '1':      # layer material <By Category>: the category's material
                m = mats.get(((self.doc['categories'].get(cid) or {}).get('proj') or {}).get('material', -1)) or {}
            cp = (m.get('cut_pattern') or {}); pat = self.doc['fill_patterns'].get(cp.get('id')) if cp.get('id') is not None else None
            if os.environ.get('RVT_DBG_WL'): print('DBGWL', eid, i, self.f.eid(l.get('m_materialId')), bool(m), repr(cp)[:80], pat is not None, len(mats), flush=True)
            if ov.get('cut_fg_visible') is False:        # cut pattern switched off by the view: Revit still prints the material's surface (model) pattern in the layer (Commercial typ. parapet 196813: 'Brick' courses)
                cp = (m.get('surface_pattern') or {}); pat = self.doc['fill_patterns'].get(cp.get('id')) if cp.get('id') is not None else None
            # strip polygon in (ax, nr) coordinates then back to view coordinates
            L = (P - c) @ ax; a0, a1 = L.min() - 1, L.max() + 1
            strip = Polygon([c + ax * a0 + nr * edges[i], c + ax * a1 + nr * edges[i], c + ax * a1 + nr * edges[i + 1], c + ax * a0 + nr * edges[i + 1]])
            piece = reg.intersection(strip)
            if piece.is_empty: continue
            if ov.get('cut_fg_visible') is False and getattr(self, '_rep_region', None) is not None and not self._rep_region.is_empty:
                piece = piece.difference(self._rep_region)
                if piece.is_empty: continue
            if pat is not None and pat.get('solid') and os.environ.get('RVT_COMPOUND_CUTFILL', '0') == '1':       # solid-fill layer (insulation, membrane): the strip filled in the pattern colour
                for g_ in getattr(piece, 'geoms', [piece]):
                    if g_.geom_type == 'Polygon' and g_.area > 1e-9:
                        prims.append({'t': 'fill', 'loops': [[list(q) for q in g_.exterior.coords]] + [[list(q) for q in r_.coords] for r_ in g_.interiors], 'color': cp.get('color') or [0, 0, 0], 'pattern': cp.get('id'), 'elem': eid, 'layer': 'cut_fill_solid'})      # under every hatch of the view (an overlapping wall's pattern stays visible)
            if pat is not None and not pat.get('solid'):
                patterns.ANCHOR = (nr, float(edges[i] + (c @ nr))) if os.environ.get('RVT_PAT_ANCHOR', '1') == '1' else None
                try: hs_ = patterns.hatch(piece, pat, scale)
                finally: patterns.ANCHOR = None
                hw_ = st['w'] if pat.get('target', 0) != 0 and os.environ.get('RVT_MODELPAT_W', '1') == '1' else _hatch_w(self.doc, scale)      # model patterns (Brick courses) are drawn at the category's cut line weight, drafting patterns at pen 1 (Revit Typ. Parapet: bricks outlined as heavily as the wall)
                prims.append({'t': 'segs', 'segs': hs_, 'style': {'w': hw_, 'rgb': cp.get('color') or [0, 0, 0], 'dash': None}, 'elem': eid, 'layer': 'cut_fill', 'pat': cp.get('id')})
            if i:                                                       # interface line between layers
                a = c + ax * a0 + nr * edges[i]; b = c + ax * a1 + nr * edges[i]
                seg = reg.intersection(Polygon([a - nr * 1e-4, b - nr * 1e-4, b + nr * 1e-4, a + nr * 1e-4]).buffer(1e-6))
                ln = reg.intersection(__import__('shapely.geometry', fromlist=['LineString']).LineString([tuple(a), tuple(b)]))
                gl = [g for g in getattr(ln, 'geoms', [ln]) if g.geom_type == 'LineString' and not g.is_empty]
                if gl: prims.append({'t': 'segs', 'segs': [[list(g.coords[0]), list(g.coords[-1])] for g in gl], 'style': dict(st, w=max(0.08, st['w'] * 0.35)), 'elem': eid, 'layer': 'cut'})

    def _pattern_frame_uv(self, eid):
        """(A 2x2, origin uv) of the element's surface-pattern frame in view coordinates for faces parallel to the view: the first
        FaceCell m_PatternPositionMap transform whose z axis is along the view direction (columns of m_3x3 = pattern x / y / z axes, measured;
        RVT_PAT_TRF_ROWS=1 reads rows: A1 P .759). None without one or with RVT_PAT_TRF=0."""
        if os.environ.get('RVT_PAT_TRF', '1') != '1' or getattr(self, '_Mv_view', None) is None: return None
        c = self.__dict__.setdefault('_pat_trf', {})
        if eid not in c:
            got = []
            try:
                cl = (self.f.rec(eid) or {'fields': {}})['fields'].get('m_cellList')
                cl = cl.get('obj') if isinstance(cl, dict) and 'obj' in cl else cl
                for cell in (cl or {}).get('m_cells') or []:
                    cell = cell.get('obj') if isinstance(cell, dict) and 'obj' in cell else cell
                    for e_ in (cell or {}).get('m_PatternPositionMap') or []:
                        t_ = e_.get('second') or {}
                        if t_.get('m_3x3') is not None and t_.get('m_or') is not None: got.append((np.asarray(t_['m_3x3'], float), np.asarray(t_['m_or'], float)))
            except Exception: got = []
            c[eid] = got
        Mv = self._Mv_view; O = self._O_view
        for M3, org in c[eid]:
            ax = M3.T if os.environ.get('RVT_PAT_TRF_ROWS', '0') != '1' else M3
            if abs(float(np.dot(Mv[2], ax[2]))) < 0.999: continue
            if np.allclose(M3, np.eye(3), atol=1e-9) and np.allclose(org, 0.0, atol=1e-9): return None
            A = np.column_stack([(Mv @ ax[0])[:2], (Mv @ ax[1])[:2]])
            return A, ((org - O) @ Mv.T)[:2]
        return None

    def surface_hatch(self, eid, cid, uvw, frs, db, eps, scale, prims, ov):
        if ov.get('surf_fg_visible') is False: return                    # view override: surface pattern off (Residential first floor)
        mats = self.materials(); by = collections.defaultdict(list)
        n = np.cross(uvw[:, 1] - uvw[:, 0], uvw[:, 2] - uvw[:, 0])
        front = n[:, 2] > 1e-9                                           # facing the viewer (w towards the eye)
        for i in np.nonzero(front)[0]:
            rs = frs[i] if i < len(frs) else None
            try: rs = int(rs)
            except Exception: continue
            if rs in mats: by[rs].append(i)
        for mid, idx in by.items():
            sp = (mats[mid].get('surface_pattern') or {})
            pid_ = ov.get('surf_fg_pattern') if ov.get('surf_fg_pattern') not in (None, -1) else sp.get('id')
            pat = self.doc['fill_patterns'].get(pid_) if pid_ is not None else None
            if not pat or pat.get('solid'): continue
            # RVT_SURFPAT_3D_DRAFT=0: a DRAFTING surface pattern is not drawn in a 3D view (2022 rst_basic S202 iso 1383083, fine, shaded: walls
            # with 'Sand - Dense' show only their shade in Revit's export, no stipple)
            if draft_surfpat_skip_3d(pat, getattr(self, '_view_kind', None), self._file_year()):
                self.stats['draft_surfpat_3d_skipped'] += 1; continue
            from shapely.ops import unary_union
            segs = []
            for jdx, M_, ax_ in self._face_planes(uvw, idx, n):
                polys = [patterns.region([uvw[i][:, :2].tolist() + [uvw[i][0, :2].tolist()]]) for i in jdx]
                reg = unary_union([p for p in polys if p is not None and p.area > 1e-6])
                if reg.is_empty: continue
                ptr_ = self._pattern_frame_uv(eid) if M_ is None and pat.get('target', 0) != 0 else None
                if ptr_ is not None:
                    # the element's own pattern frame (Align / rotate in Revit: FaceCell m_PatternPositionMap), 2021 Technical school floor 156686
                    from shapely.affinity import affine_transform
                    A_, o_ = ptr_; Ai = np.linalg.inv(A_); t_ = -Ai @ o_; clip0_ = patterns.CLIP; wuv0_ = patterns.WORLD_UV
                    co_ = [Ai[0, 0], Ai[0, 1], Ai[1, 0], Ai[1, 1], float(t_[0]), float(t_[1])]
                    try:
                        if clip0_ is not None: patterns.CLIP = affine_transform(clip0_, co_)
                        patterns.WORLD_UV = (0.0, 0.0)
                        sg = patterns.hatch(affine_transform(reg, co_), pat, scale)
                    finally: patterns.CLIP = clip0_; patterns.WORLD_UV = wuv0_
                    if sg: segs += (np.asarray(sg, float) @ A_.T + o_).tolist()
                    self.stats['pattern_frame_faces'] += 1
                elif M_ is None: segs += patterns.hatch(reg, pat, scale)
                else:
                    from shapely.affinity import affine_transform
                    Mi = np.linalg.inv(M_); co_ = [Mi[0, 0], Mi[0, 1], Mi[1, 0], Mi[1, 1], 0.0, 0.0]; clip0_ = patterns.CLIP; wuv0_ = patterns.WORLD_UV
                    try:
                        if clip0_ is not None: patterns.CLIP = affine_transform(clip0_, co_)         # the view clip lives in view coordinates, the hatch in face coordinates
                        if wuv0_ is not None and ax_ is not None and getattr(self, '_world_uvw', None) is not None and os.environ.get('RVT_SURF_ORIGIN', '1') == '1':
                            patterns.WORLD_UV = tuple(face_origin(Mi, ax_, uvw[jdx[0]][0], self._world_uvw))
                        sg = patterns.hatch(affine_transform(reg, co_), pat, scale)
                    finally: patterns.CLIP = clip0_; patterns.WORLD_UV = wuv0_
                    if sg: segs += (np.asarray(sg, float) @ M_.T).tolist()
            if not segs: continue
            if not segs or len(segs) > 80000: continue
            # depth of each hatch segment: nearest face plane under its midpoint is approximated by the buffer itself -> keep if the
            # buffer depth at the midpoint belongs to this element (|w - zb| small): sample w from the element's own triangles
            S = np.array(segs, float)                                    # (k,2,2)
            mids = S.mean(1)
            w = self._depth_at(uvw[idx], mids)
            ok = ~np.isnan(w)
            cw_ = getattr(self, '_cut_w', None)
            if cw_ is not None: ok &= ~(w > cw_ + 1e-6)             # the part of the face in front of the cut plane is removed (Revit shows the roof beyond a section cut without its surface pattern: Commercial canopy detail)
            if not ok.any(): continue
            seg3 = np.concatenate([S[ok], np.repeat(w[ok][:, None, None], 2, 1)], 2)
            vis = db.visible_parts(seg3, eps * 1.5)
            if os.environ.get('RVT_DBG_SURF'): print('SURF', eid, 'segs', len(segs), 'ok', int(ok.sum()), 'vis', len(vis), 'cut_w', cw_, 'w range', float(np.nanmin(w)), float(np.nanmax(w)))
            col = ov.get('surf_fg_color') if isinstance(ov.get('surf_fg_color'), list) else (sp.get('color') or [0, 0, 0])
            if vis: prims.append({'t': 'segs', 'segs': [[a[:2].tolist(), b[:2].tolist()] for a, b in vis], 'style': {'w': _hatch_w(self.doc, scale), 'rgb': col, 'dash': None}, 'elem': eid, 'layer': 'surface_fill'})

    def _face_planes(self, uvw, idx, n):
        """front faces of one material grouped by plane: [(triangle indices, M)] where M maps the face's own (horizontal, up-slope) axes to view (u, v): surface patterns are laid in the face plane
        and projected, so a sloped roof's courses are foreshortened by sin(pitch) (Residential north elevation: Revit's shingle rows 0.229 ft vs 0.504 ft unprojected = sin 26.6 deg);
        M None = face parallel to the view plane (or horizontal / edge-on: identity)"""
        up = getattr(self, '_up_view', None)
        if up is None or os.environ.get('RVT_SURF_SLOPE', '1') != '1': return [(idx, None, None)]
        nn = n[idx] / np.maximum(np.linalg.norm(n[idx], axis=1), 1e-12)[:, None]
        groups = collections.defaultdict(list)
        for k_, (i, nu) in enumerate(zip(idx, nn)): groups[tuple(np.round(nu, 2))].append(k_)
        if len(groups) > 12: return [(idx, None, None)]
        out = []
        for key, ks in groups.items():
            jdx = [idx[k_] for k_ in ks]
            nu = nn[ks].mean(0); nu /= max(np.linalg.norm(nu), 1e-12)
            a1 = np.cross(up, nu); ln = np.linalg.norm(a1)
            if ln < 0.2: out.append((jdx, None, None)); continue
            a1 /= ln; a2 = np.cross(nu, a1)
            M = np.array([[a1[0], a2[0]], [a1[1], a2[1]]])
            if abs(np.linalg.det(M)) < 0.12 or np.allclose(M, np.eye(2), atol=1e-3): out.append((jdx, None, None)); continue
            out.append((jdx, M, (a1, a2)))
        return out

    @staticmethod
    def _depth_at(tris, pts):
        """w of the nearest triangle covering each (u,v) point (nan when uncovered); tris (n,3,3), pts (k,2)"""
        out = np.full(len(pts), np.nan)
        for t in tris:
            a, b, c = t[0, :2], t[1, :2], t[2, :2]
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-12: continue
            lo = np.minimum(np.minimum(a, b), c); hi = np.maximum(np.maximum(a, b), c)
            m = (pts[:, 0] >= lo[0]) & (pts[:, 0] <= hi[0]) & (pts[:, 1] >= lo[1]) & (pts[:, 1] <= hi[1])
            if not m.any(): continue
            P = pts[m]
            l1 = ((b[1] - c[1]) * (P[:, 0] - c[0]) + (c[0] - b[0]) * (P[:, 1] - c[1])) / den
            l2 = ((c[1] - a[1]) * (P[:, 0] - c[0]) + (a[0] - c[0]) * (P[:, 1] - c[1])) / den
            l3 = 1 - l1 - l2
            inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not inside.any(): continue
            w = l1 * t[0, 2] + l2 * t[1, 2] + l3 * t[2, 2]
            idx = np.nonzero(m)[0][inside]; wi = w[inside]
            cur = out[idx]; out[idx] = np.where(np.isnan(cur) | (wi > cur), wi, cur)
        return out

    def solid_material(self, frs):
        """most common face material of a solid: per-triangle render style ids (rvt_mesh 'frs'), a MaterialElem or a graphics style with a material"""
        if not frs: return None
        mats = self.materials(); c = collections.Counter()
        for rs in frs:
            if rs is None: continue
            try: rs = int(rs)
            except Exception: continue
            if rs >= 2 ** 31: continue
            if rs in mats: c[rs] += 1
            else:
                m = (self.doc['gstyles'].get(rs) or {}).get('material')
                if m not in (None, -1): c[m] += 1
        return c.most_common(1)[0][0] if c else None

    def type_params(self, eid):
        """paramset of the element's type (walls, floors, roofs, ceilings): {param id: value}, None if no host type"""
        r = self.f.rec(eid)
        if not r: return None
        fl = r['fields']
        tid = None
        for k in ('m_WallAttributesId', 'm_floorAttributesId', 'm_FloorAttributesId', 'm_roofAttributesId', 'm_ceilingAttributesId', 'm_typeId', 'm_symbolId'):
            if k in fl: tid = self.f.eid(fl[k]); break
        if tid in (None, -1): return None
        t = self.f.rec(tid)
        if not t: return None
        from .decode import Decoder
        return Decoder._paramset(self, t['fields'])

    E = property(lambda s: s.f.eid)

    def _tess(self, s):
        tg = _tess_fn()
        try: t = tg(s['geo'])
        except Exception: self.stats['tess_error'] += 1; return None
        tris = np.asarray(t['tris'], float).reshape(-1, 3, 3)
        if not len(tris): return tris, [], []
        tris = tris @ np.asarray(s['R'], float).T + np.asarray(s['o'], float)
        return tris, t.get('fidx'), t.get('frs')

    @staticmethod
    def _loops(segs, tol=1e-6):
        """chain cut segments into polylines (closed where possible)"""
        key = lambda p: (round(p[0] / tol), round(p[1] / tol))
        adj = collections.defaultdict(list)
        for i, (a, b) in enumerate(segs): adj[key(a)].append((i, 0)); adj[key(b)].append((i, 1))
        used = [False] * len(segs); loops = []
        for i in range(len(segs)):
            if used[i]: continue
            used[i] = True; a, b = segs[i]; line = [a.tolist(), b.tolist()]; cur = b
            for _ in range(len(segs)):
                nxt = [(j, e) for j, e in adj[key(cur)] if not used[j]]
                if not nxt: break
                j, e = nxt[0]; used[j] = True
                cur = segs[j][1 - e]; line.append(cur.tolist())
            loops.append(line)
        return loops


def _arc3(a, b, c, n=24):
    """points of the circle arc a -> c through b (None when collinear)"""
    ax, ay = a; bx, by = b; cx, cy = c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12: return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    ctr = np.array([ux, uy]); r = np.linalg.norm(a - ctr)
    th = [math.atan2(*(q - ctr)[::-1]) for q in (a, b, c)]
    t0, t1, t2 = th
    d1 = (t1 - t0 + math.pi) % (2 * math.pi) - math.pi        # signed sweep a -> b
    d2 = (t2 - t1 + math.pi) % (2 * math.pi) - math.pi
    if d1 * d2 < 0: return None
    tot = d1 + d2
    return [ctr + r * np.array([math.cos(t0 + tot * k / n), math.sin(t0 + tot * k / n)]) for k in range(n + 1)]


def _hang(prims):
    """marker heads hang outside the crop region: they stay part of the exported picture (like datum heads)"""
    for p in prims: p['hang'] = True
    return prims
