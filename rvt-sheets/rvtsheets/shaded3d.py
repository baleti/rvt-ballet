"""Shaded 3D view (perspective or orthographic) as an image for sheets: pinhole camera from the view's origin/direction/up and the crop box
(perspective views store the crop as tangents at unit distance: bounds = [[right, left], [top, bottom], [far, near]] -> field of view),
per-triangle material colours, Lambert shading with one sun + ambient, numba z-buffer, sky gradient background. Output: PNG bytes.
Not a Revit-exact renderer (no shadows, textures, entourage): a faithful-colour massing view like Revit's 'Shaded' style."""
import io, math, os
import numpy as np
from numba import njit


@njit(cache=True)
def _raster(tx, ty, tz, col, alpha, W, H, zb, img):
    """tx,ty (n,3) pixel coordinates, tz (n,3) 1/depth, col (n,3) uint8 -> img (H,W,3), zb (H,W) max 1/depth"""
    for t in range(tx.shape[0]):
        x0, x1, x2 = tx[t, 0], tx[t, 1], tx[t, 2]; y0, y1, y2 = ty[t, 0], ty[t, 1], ty[t, 2]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12: continue
        xmin = max(int(math.floor(min(x0, x1, x2))), 0); xmax = min(int(math.ceil(max(x0, x1, x2))), W - 1)
        ymin = max(int(math.floor(min(y0, y1, y2))), 0); ymax = min(int(math.ceil(max(y0, y1, y2))), H - 1)
        for yy in range(ymin, ymax + 1):
            py = yy + 0.5
            for xx in range(xmin, xmax + 1):
                px = xx + 0.5
                a = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / den
                b = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / den
                c = 1.0 - a - b
                if a < -1e-9 or b < -1e-9 or c < -1e-9: continue
                z = a * tz[t, 0] + b * tz[t, 1] + c * tz[t, 2]
                if z > zb[yy, xx]:
                    al = alpha[t]
                    if al >= 0.999:
                        zb[yy, xx] = z
                        img[yy, xx, 0] = col[t, 0]; img[yy, xx, 1] = col[t, 1]; img[yy, xx, 2] = col[t, 2]
                    else:                                              # transparent (glass): blend over what is there, keep the depth behind
                        img[yy, xx, 0] = np.uint8(al * col[t, 0] + (1 - al) * img[yy, xx, 0])
                        img[yy, xx, 1] = np.uint8(al * col[t, 1] + (1 - al) * img[yy, xx, 1])
                        img[yy, xx, 2] = np.uint8(al * col[t, 2] + (1 - al) * img[yy, xx, 2])


def render(tris, colors, alphas, eye, right, up, fwd, tan_x, tan_y, width_px, perspective=True, ortho_half=None, centre=(0.0, 0.0), sun=(-0.4, -0.5, 0.75),
           sky=((176, 197, 218), (232, 238, 244)), ground=(150, 150, 150), gain=1.0, plan=False, caster=None, horizon=False, soft=None, view_sun=None, flat=False, ao=False):
    """tris (n,3,3) world feet, colors (n,3) 0..255 base colours. tan_x/tan_y: half field of view tangents (perspective) or None.
    Returns (png bytes, width, height). Camera looks along fwd; right/up orthonormal."""
    if perspective:
        W = int(width_px); H = max(1, int(round(W * tan_y / tan_x)))
    else:
        W = int(width_px); H = max(1, int(round(W * ortho_half[1] / ortho_half[0])))
    rel = tris - eye
    X = rel @ right; Y = rel @ up; D = rel @ fwd                                  # camera coordinates
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1); ln[ln == 0] = 1; n = n / ln[:, None]
    to_eye = -(rel.mean(1))
    if not perspective and os.environ.get('RVT_ORTHO_FLIP', '0') == '1': to_eye = np.broadcast_to(-np.asarray(fwd, float), to_eye.shape)      # parallel projection: every view ray runs along fwd (a finite eye point flipped faces far from the view axis); OFF by default until the ortho light is refit: with the old facing Revit-fitted constants put M601 iso faces at 170 vs Revit 190, with the flip at 210 (past the 200 ink cut: M601 -22, S202 -3.6)
    facing = (n * to_eye).sum(1)
    n[facing < 0] *= -1                                                          # two-sided shading
    L = np.asarray(sun, float); L = L / np.linalg.norm(L)
    shade = 0.45 + 0.55 * np.clip((n * L).sum(1), 0, 1) ** 0.8                  # ambient + diffuse
    if perspective and not plan and tuple(sun) == (-0.4, -0.5, 0.75) and os.environ.get('RVT_CAMLIGHT', '1') == '1':      # fitted on Revit PDFs: the light is fixed to the camera (from upper left, in the image plane), not to the world
        _p = [float(x) for x in os.environ.get('RVT_CAMLIGHT_P', '-0.77,0.64,-0.03,0.37,1.05,1.25').split(',')]
        Lc = _p[0] * np.asarray(right, float) + _p[1] * np.asarray(up, float) + _p[2] * np.asarray(fwd, float); Lc = Lc / np.linalg.norm(Lc)
        shade = _p[3] + _p[4] * np.clip((n * Lc).sum(1), 0, 1) ** _p[5]
    if view_sun is not None:
        # view-relative sun (ortho 3D, lighting on): ambient + intensity-scaled diffuse, light fixed to the camera (see view_sun_model)
        (lr, lu, le), a_, k_ = view_sun
        Lc = lr * np.asarray(right, float) + lu * np.asarray(up, float) - le * np.asarray(fwd, float); Lc = Lc / np.linalg.norm(Lc)
        shade = a_ + k_ * np.clip((n * Lc).sum(1), 0, 1)
    if plan:                                                                     # near-vertical light: flat faces brightest (x1.5), roof facets away from the sun darker (x1.17), as in Revit's shaded plan
        L2 = np.array([-0.19, 0.10, 0.975]); L2 /= np.linalg.norm(L2)
        shade = 0.2 + 0.8 * np.clip((n * L2).sum(1), 0, 1) ** 1.5
        if soft is not None:                                                     # terrain is smooth-shaded in Revit: slopes only tint the flat colour (Residential site: no near-black facets)
            flat0 = 0.2 + 0.8 * float(np.clip(L2[2], 0, 1)) ** 1.5
            sm = np.asarray(soft, bool)
            shade = np.where(sm, flat0 + 0.3 * (shade - flat0), shade)
    if flat: shade = np.ones(len(shade))                                         # 'Consistent Colors' (m_surfaces 7): material colour regardless of the light
    g_ = np.full(len(shade), 1.0) * np.asarray(gain, float)
    if plan and soft is not None and os.environ.get('RVT_PLAN_SOFTGAIN'): g_ = np.where(np.asarray(soft, bool), float(os.environ['RVT_PLAN_SOFTGAIN']), g_)      # terrain: its own gain
    col = np.clip(colors * (shade * g_)[:, None], 0, 255).astype(np.uint8)
    if flat: col = np.clip(colors, 0, 255).astype(np.uint8)          # Consistent Colors: material colour on every face, no light
    _dbg = os.environ.get('RVT_SHADE_DEBUG')      # analysis aid: 'normal' paints the (viewer-facing) unit normal as colour, 'flat' the unshaded base colour
    if _dbg == 'normal': col = np.clip((n + 1) * 127.5, 0, 255).astype(np.uint8)
    elif _dbg == 'camnormal':      # camera-space unit normal facing the viewer along fwd (r, u, toward-eye) as colour
        _nc = np.stack([n @ np.asarray(right, float), n @ np.asarray(up, float), -(n @ np.asarray(fwd, float))], 1); _nc[_nc[:, 2] < 0] *= -1
        col = np.clip((_nc + 1) * 127.5, 0, 255).astype(np.uint8)
    elif _dbg in ('flat', 'id'): col = np.clip(colors, 0, 255).astype(np.uint8)
    elif _dbg == 'mask': col = np.full((len(colors), 3), 1, np.uint8)
    # near-plane clipping: drop triangles with any vertex behind 0.1 ft (cheap; entourage rarely crosses the eye)
    keep = (D > 0.1).all(1)
    X, Y, D, col, alphas = X[keep], Y[keep], D[keep], col[keep], np.asarray(alphas, float)[keep]
    order = np.argsort(alphas < 0.999, kind='stable')                            # opaque first, transparent last
    X, Y, D, col, alphas = X[order], Y[order], D[order], col[order], alphas[order]
    if perspective:
        px = ((X / D - centre[0]) / tan_x * 0.5 + 0.5) * W; py = (0.5 - (Y / D - centre[1]) / tan_y * 0.5) * H; iz = 1.0 / D
    else:
        px = ((X - centre[0]) / ortho_half[0] * 0.5 + 0.5) * W; py = (0.5 - (Y - centre[1]) / ortho_half[1] * 0.5) * H; iz = 1.0 / np.maximum(D, 0.1)
    zb = np.full((H, W), -1.0); img = np.zeros((H, W, 3), np.uint8)
    # background: sky gradient (top -> horizon), ground below the horizon when the camera is level-ish
    t = np.linspace(0, 1, H)[:, None, None]
    if not horizon and not plan and os.environ.get('RVT_SKY_K', '0.6') != '0': t = np.clip(t / float(os.environ.get('RVT_SKY_K', '0.6')), 0, 1)      # Revit's sky reaches its horizon colour at about 60 percent of the image height
    img[:] = (np.array(sky[0]) * (1 - t) + np.array(sky[1]) * t).astype(np.uint8)
    if horizon and perspective:
        # per-row elevation of the camera ray: sky gradient (zenith -> horizon) above the horizon, ground colour below it
        yv = (0.5 - (np.arange(H) + 0.5) / H) * 2 * tan_y + centre[1]
        dz = fwd[2] + yv * up[2]
        tt = np.clip(1 - dz / 0.38, 0, 1)[:, None]
        rows = (np.array(sky[0]) * (1 - tt) + np.array(sky[1]) * tt)
        rows[dz < 0] = ground
        img[:] = rows[:, None, :].astype(np.uint8)
    if len(px):
        _raster(np.ascontiguousarray(px), np.ascontiguousarray(py), np.ascontiguousarray(iz), np.ascontiguousarray(col), np.ascontiguousarray(alphas), W, H, zb, img)
        if ao and perspective and not os.environ.get('RVT_SHADE_DEBUG'): _ambient_occlusion(zb, img)      # perspective only: 1 / depth is affine on a plane there (no public ortho view has ambient shadows); debug renders (element ids) stay exact
    if plan and os.environ.get('RVT_PLAN_SHADOW', '1') == '1' and len(px):
        # cast shadows of what stands above the ground (Revit's shaded plan: dark band right of / below the building): every triangle is projected along the light
        # (vertex shift proportional to its height, so vertical walls sweep a band), the mask darkens only surfaces lying low (ground, pads, paving)
        from PIL import Image as _I, ImageDraw
        zt = (-rel @ fwd)[keep][order] if False else None
        hgt = (tris[:, :, 2])[keep][order]
        tall = hgt.max(1) > 1.0
        if caster is not None: tall &= np.asarray(caster)[keep][order]
        if tall.any():
            kx, ky = SHADOW_K
            m = _I.new('L', (W, H), 0); dr = ImageDraw.Draw(m)
            ppm = W / (2 * ortho_half[0])                                  # pixels per foot
            for t in np.nonzero(tall)[0]:
                poly = [(float(px[t, k] + kx * hgt[t, k] * ppm), float(py[t, k] + ky * hgt[t, k] * ppm)) for k in range(3)]
                dr.polygon(poly, fill=255)
            mk = np.asarray(m) > 0
            surf_z = eye[2] - 1.0 / np.maximum(zb, 1e-6)                    # height of the visible surface (zb = 1 / depth)
            low = (zb > 0) & (surf_z < 4.0)
            sh = mk & low
            img[sh] = (img[sh].astype(float) * SHADOW_DARK).astype(np.uint8)
    from PIL import Image
    bio = io.BytesIO(); Image.fromarray(img).save(bio, 'PNG', optimize=False, compress_level=3)
    return bio.getvalue(), W, H


SHADOW_K = (0.21, 0.15)          # screen px shift per foot of height as a fraction of a pixel-per-foot: x right, y down (Commercial cover sheet site: shadow 4.4 ft right of / 4 ft below a 26 ft building)
SHADOW_DARK = 0.42
PLANT_GREY = (78, 78, 78)      # Revit's shaded views draw planting (RPC entourage) as dark charcoal two-tone silhouettes, not green
SITE_CATS = {-2001340, -2001360}                                   # topography, planting?: green when no material colour


def ao_params():
    """RVT_AO = 'radius (fraction of the image width), strength, tolerance (fraction of 1 / depth), blur (x radius, 0 = none)'; default fitted on
    Snowdon Site G100 (sweep of 12 settings: tree tone mean difference 0 to 4 grey)"""
    v = [float(x) for x in os.environ.get('RVT_AO', '0.08,0.9,0.025,0').split(',')]
    return (v + [0.0])[:4]


def _ambient_occlusion(zb, img):
    """screen-space ambient occlusion on the depth buffer (zb = 1 / depth, -1 = background): a pixel is darkened by the share of its
    neighbours (16 directions x 3 radii) that stand in front of the plane through it (1 / depth is affine in screen space for a plane, so a
    tilted face occludes nothing); an occluder counts only when its 1 / depth is less than (1 + 40 x radius / width) times the pixel's. Revit 'Ambient Shadows' (view m_shadows.m_ambientShadows): Snowdon Site G100 dense paper-material trees print 159-217
    grey in Consistent Colors where their flat colour is 231"""
    r_, k_, tol_, blur_ = ao_params()
    H, W = zb.shape; fg = zb > 0
    if not fg.any() or k_ <= 0: return
    R = max(2, int(round(r_ * W)))
    z = np.where(fg, zb, 0.0)
    gx = np.zeros_like(z); gy = np.zeros_like(z)
    fx = z[:, 1:] - z[:, :-1]; fy = z[1:, :] - z[:-1, :]
    gx[:, 1:-1] = np.where(np.abs(fx[:, 1:]) < np.abs(fx[:, :-1]), fx[:, 1:], fx[:, :-1]); gy[1:-1, :] = np.where(np.abs(fy[1:, :]) < np.abs(fy[:-1, :]), fy[1:, :], fy[:-1, :])
    occ = np.zeros_like(z); n = 0
    zp = np.pad(z, R, constant_values=0.0)
    for rad in (R / 3.0, 2 * R / 3.0, float(R)):
        for a in np.linspace(0, 2 * np.pi, 16, endpoint=False):
            ox = int(round(rad * np.cos(a))); oy = int(round(rad * np.sin(a)))
            if ox == 0 and oy == 0: continue
            q = zp[R + oy:R + oy + H, R + ox:R + ox + W]
            pred = z + gx * ox + gy * oy
            d = q - pred
            occ += (q > 0) & (d > tol_ * z) & (q < z * (1 + 4 * rad / W * 10))
            n += 1
    o_ = np.clip(occ / max(n, 1), 0, 1)
    if blur_ > 0:      # Revit's ambient shadows are soft: the occlusion share averaged over the foreground within blur x radius
        from scipy.ndimage import uniform_filter
        sz = max(3, int(round(blur_ * R)) | 1); wf = uniform_filter(fg.astype(float), sz)
        o_ = np.where(fg, uniform_filter(o_ * fg, sz) / np.maximum(wf, 1e-6), 0.0)
    f = 1.0 - k_ * o_
    img[fg] = np.clip(img[fg].astype(float) * f[fg][:, None], 0, 255).astype(np.uint8)


def view_background(drawer, vid):
    """ViewDisplayMgr.m_background of a view (m_type 0 none, 257 / 512 sky), {} when absent"""
    try: return dict(drawer.f.rec(vid)['fields']['m_pViewDisplayMgr']['obj'].get('m_background') or {})
    except Exception: return {}


def has_sky(drawer, v):
    """perspective 3D view with a sky background (Commercial 'Section Perspective': hidden-line style in the file, Revit's sheet export shows grey shaded surfaces under a dark blue sky)"""
    return v.get('kind') == '3d' and (v.get('crop') or {}).get('proj_method') == 2 and view_background(drawer, v['id']).get('m_type') == 512 and os.environ.get('RVT_SKYVIEW', '1') == '1'


def _clip_section_box(v, T, C, A):
    """cut triangles at the section box planes, keeping each triangle's colour / alpha (groups by colour)"""
    sb = v.get('section_box') or {}
    if not sb.get('on'): return T, C, A
    from .viewdraw import _clip_tris_halfspace
    o = np.asarray(sb['origin'], float); B = np.asarray(sb['basis'], float)
    key = np.concatenate([C, A[:, None]], 1); uk, inv = np.unique(key, axis=0, return_inverse=True)
    outT, outC, outA = [], [], []
    for g in range(len(uk)):
        t = T[inv.ravel() == g]
        for i in range(3):
            hi, lo = sb['bounds'][i]; n = B[i]
            t = _clip_tris_halfspace(t, n, float(o @ n + hi))
            if len(t): t = _clip_tris_halfspace(t, -n, float(-(o @ n + lo)))
            if not len(t): break
        if len(t): outT.append(t); outC.append(np.tile(uk[g][:3], (len(t), 1))); outA.append(np.full(len(t), uk[g][3]))
    if not outT: return T[:0], C[:0], A[:0]
    return np.concatenate(outT), np.concatenate(outC), np.concatenate(outA)


def _surface_pattern_lines(drawer, T, MT, eye, bx, pd, W):
    """thin dark quads for the horizontal courses of model surface patterns (siding, brick bed joints) on vertical faces: lines z = origin + k * offset of the pattern's horizontal
    grids, clipped to each triangle, one pixel wide at the camera distance, a hair in front of the face so the depth test hides them where the face is hidden"""
    mats = drawer.materials(); fp = drawer.doc['fill_patterns']
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); ln = np.linalg.norm(n, axis=1); ln[ln == 0] = 1; n = n / ln[:, None]
    vert = np.abs(n[:, 2]) < 0.15
    tan_x = (bx[0] - bx[1]) / 2 / pd
    outT = []
    for mid in np.unique(MT[vert]):
        if mid < 0: continue
        sp = (mats.get(int(mid)) or {}).get('surface_pattern') or {}
        pat = fp.get(sp.get('id')) if sp.get('id') is not None else None
        if not pat or pat.get('solid') or pat.get('target', 0) != 1: continue
        sel = np.nonzero(vert & (MT == mid))[0]
        if not len(sel): continue
        for g in pat.get('grids') or []:
            if g.get('segments') or abs(np.sin(g['angle'])) > 1e-3: continue            # continuous horizontal lines only
            off = abs(g['offset'])
            if off < 0.05 or off > 5: continue
            z0 = g['origin'][1]
            Ts = T[sel]; zmin = Ts[:, :, 2].min(1); zmax = Ts[:, :, 2].max(1)
            k0 = int(np.floor((zmin.min() - z0) / off)); k1 = int(np.ceil((zmax.max() - z0) / off))
            if k1 - k0 > 400: continue
            for k in range(k0, k1 + 1):
                z = z0 + k * off
                m_ = (zmin < z) & (zmax > z)
                if not m_.any(): continue
                Q = Ts[m_]; nn = n[sel][m_]
                d = Q[:, :, 2] - z                                         # signed height of the three corners
                pts = []
                for a_, b_ in ((0, 1), (1, 2), (2, 0)):
                    cr = (d[:, a_] * d[:, b_]) < 0
                    t_ = np.where(cr, d[:, a_] / np.where(cr, d[:, a_] - d[:, b_], 1), 0.0)
                    pts.append((cr, Q[:, a_] + (Q[:, b_] - Q[:, a_]) * t_[:, None]))
                # two crossing edges per triangle
                P0 = np.zeros((len(Q), 3)); P1 = np.zeros((len(Q), 3)); cnt = np.zeros(len(Q), int)
                for cr, pt in pts:
                    for row in np.nonzero(cr)[0]:
                        if cnt[row] == 0: P0[row] = pt[row]
                        elif cnt[row] == 1: P1[row] = pt[row]
                        cnt[row] += 1
                ok = cnt == 2
                if not ok.any(): continue
                P0, P1, nn = P0[ok], P1[ok], nn[ok]
                mid_ = (P0 + P1) / 2; dist = np.linalg.norm(mid_ - eye, axis=1)
                pxf = 2 * tan_x * dist / W
                dense = off / pxf < 6.0                                 # courses closer than 6 px alias into a dark mass (brick bed joints at 1:100): not drawn, like Revit's shaded export
                if dense.all(): continue
                if dense.any(): P0, P1, nn, mid_, dist, pxf = P0[~dense], P1[~dense], nn[~dense], mid_[~dense], dist[~dense], pxf[~dense]
                wz = pxf * 1.3
                fr = nn * 0.02                                           # a hair in front of the face (pointing to the eye side below)
                to_eye = eye - mid_; flip = (nn * to_eye).sum(1) < 0; fr[flip] *= -1
                up = np.zeros_like(P0); up[:, 2] = wz
                A_, B_ = P0 + fr, P1 + fr
                outT.append(np.stack([A_, B_, B_ + up], 1)); outT.append(np.stack([A_, B_ + up, A_ + up], 1))
    if not outT: return np.zeros((0, 3, 3)), np.zeros((0, 3)), np.zeros(0)
    Tl = np.concatenate(outT)
    return Tl, np.tile(np.array([130.0, 130.0, 130.0]), (len(Tl), 1)), np.ones(len(Tl))


def view_image(drawer, vid, width_px=1600, max_tris=2_000_000):
    """shaded image of 3D view `vid` through the ViewDrawer machinery: (png, w, h)"""
    got = collect(drawer, vid, max_tris)
    if got is None: return None
    T, C, A, (O, X, Y, Z, c, persp), _K = got
    v_ = drawer.doc['views'][vid]
    MT_ = getattr(drawer, '_collect_mt', None)
    if os.environ.get('RVT_SURFPAT_LINES', '1') == '1' and MT_ is not None and len(MT_) == len(T) and ((v_.get('display') or {}).get('m_model') or {}).get('m_bShowSurfacePatterns') and not (v_.get('section_box') or {}).get('on'):
        try:
            Tl, Cl, Al = _surface_pattern_lines(drawer, T, MT_, O, (c.get('bounds') or [[1, -1]])[0], c.get('proj_dist') or 0.1, width_px)
            if len(Tl): T = np.concatenate([T, Tl]); C = np.concatenate([C, Cl]); A = np.concatenate([A, Al])
        except Exception: drawer.stats['surfpat_lines_error'] += 1
    T, C, A = _clip_section_box(v_, T, C, A)
    if not len(T): return None
    hlr_sky = view_background(drawer, vid).get('m_type') == 512
    if hlr_sky: C = np.full_like(C, 255.0)           # hidden-line style: surfaces are neutral (white, shaded by the light) not material coloured
    sky = ((36, 62, 112), (125, 155, 195)) if hlr_sky else ((176, 197, 218), (232, 238, 244))      # Revit's 'sky' background: dark blue at the zenith fading to the horizon
    bg_ = view_background(drawer, vid)
    if bg_.get('m_type') == 256 and isinstance(bg_.get('m_backgroundColor'), int) and os.environ.get('RVT_BG_SOLID', '1') == '1':
        cc_ = bg_['m_backgroundColor']; col_ = (cc_ & 255, (cc_ >> 8) & 255, (cc_ >> 16) & 255)
        sky = (col_, col_)            # background type 256 = one solid colour (Revit 2024 PDF Snowdon Site G100 cover view: 242 grey, no sky gradient)
    b = c.get('bounds') or [[1, -1], [1, -1], [0, 0]]
    # m_surfaces 7 = Consistent Colors: faces print in their flat material colour (Revit 2024 PDF, Snowdon Site G100 cover view: glass 105,187,199 vs flat
    # 107,190,204, lit 78,139,149; greens within 3-15 levels, the rest from ambient shadows, which only this view enables). RVT_SHADE7_FLAT=0: lit as Shaded
    flat_ = ((v_.get('display') or {}).get('m_model') or {}).get('m_surfaces') == 7 and os.environ.get('RVT_SHADE7_FLAT', '1') == '1'
    ao_ = bool(((v_.get('display') or {}).get('m_shadows') or {}).get('m_ambientShadows')) and os.environ.get('RVT_AMBIENT_SHADOWS', '1') == '1'
    if persp:
        # crop bounds of a perspective view = tangents on the unit-distance plane: [[right, left], [top, bottom], ...]
        pd = c.get('proj_dist') or 0.1                           # distance of the crop plane from the eye (feet)
        png, w, h = render(T, C, A, O, X, Y, Z, (b[0][0] - b[0][1]) / 2 / pd, (b[1][0] - b[1][1]) / 2 / pd, width_px, True, sky=sky, horizon=hlr_sky, ground=(160, 160, 150),
                           centre=((b[0][0] + b[0][1]) / 2 / pd, (b[1][0] + b[1][1]) / 2 / pd), flat=flat_, ao=ao_)
    else:
        half = ((b[0][0] - b[0][1]) / 2, (b[1][0] - b[1][1]) / 2)
        png, w, h = render(T, C, A, O, X, Y, Z, None, None, width_px, False, ortho_half=half, flat=flat_)
    return png, w, h


def _wall_exterior_material(drawer, eid):
    """material id of the first (exterior) layer with width of a compound wall's type, None when unknown"""
    try:
        cs = drawer._compound_of(eid)
        from .reader import ob
        for l in (cs or {}).get('m_layers') or []:
            l = ob(l)
            if (l.get('m_layerWidth') or 0) > 1e-6: return drawer.f.eid(l.get('m_materialId'))
    except Exception: pass
    return None


def _param_material_color(drawer, eid, mats):
    """colour of the material held in an element instance parameter (topography surfaces: Material = Site - Grass / Site - Sidewalk), None when absent"""
    try:
        r = drawer.f.rec(eid, drawer.vis.info.info[eid]['cls'])
        own = r['fields'].get('m_materialId')                      # model text (Text3dElem) and similar elements hold the material id directly
        if own is not None:
            mc = (mats.get(int(drawer.f.eid(own))) or {}).get('color')
            if mc and any(mc): return mc
        pv = ((r['fields'].get('m_pParamValueSetElementId') or {}).get('obj') or {}).get('m_paramSet') or []
        for q in pv:
            mc = (mats.get(int(drawer.f.eid(q.get('m_value')))) or {}).get('color')
            if mc and any(mc):
                k = float(os.environ.get('RVT_SITE_MATK', '1.43')) if drawer.vis.info.info[eid]['cat'] in SITE_CATS else 1.0      # Revit's shaded terrain is lighter than its material colour (grass 78,100,75 prints 112,142,108 in plan and 3D)
                return tuple(min(255, c * k) for c in mc)
    except Exception: pass
    return None


SINGLELINE_DUCT_CATS = (-2008000, -2008010, -2008020)      # Ducts, Duct Fittings, Flex Ducts


def shade_skip_singleline(cid, detail):
    """RVT_SHADE_DUCT_SINGLE: coarse ducts / duct fittings / flex ducts are single lines (viewdraw, RVT_DUCT_SINGLELINE): no body in the shaded image"""
    return cid in SINGLELINE_DUCT_CATS and (detail or 2) == 1 and os.environ.get('RVT_DUCT_SINGLELINE', '1') == '1' \
        and os.environ.get('RVT_SHADE_DUCT_SINGLE', '1') == '1'


def collect(drawer, vid, max_tris=2_000_000):
    """world-space triangles of 3D view `vid` with colours, alphas and category ids, and the camera: (T, C, A, (O, X, Y, Z, crop, persp), K) or None"""
    import collections
    cc = getattr(drawer, '_collect_cache', None)
    if cc and cc[0] == (vid, max_tris): return cc[1]            # shaded image and edge overlay of one view share one collection
    from .scene import Walker, ViewCtx
    doc = drawer.doc; v = doc['views'][vid]; ev = drawer.vis.effective(v)
    O, X, Y, Z = drawer.frame(v)
    Z = -Z                                    # stored view direction points from the target towards the eye; the camera looks along -dir
    c = v.get('crop') or {}
    persp = c.get('proj_method') == 2
    ctx = ViewCtx(Z, detail=ev.get('detail_level') or 2, kind='3d', scale=1)
    W = Walker(drawer.f, ctx); W.is_2d = lambda e: False; W.invisible_gs = set()
    mats = drawer.materials(); elems = drawer.vis.elements(vid)
    T = []; C = []; A = []; K = []; MT = []; ext_mat = {}; EI = []      # EI: element id per triangle (analysis: RVT_SHADE_DEBUG=id)
    for eid in elems:
        info = drawer.vis.info.info[eid]
        if info['cls'] in ('Grid', 'Level', 'RefPlane', 'IndependentTag', 'RoomTag', 'LinearDimString', 'TextNote', 'InteriorElev', 'InteriorElevArrow', 'Section') or info['cls'] in ('RoomElem',): continue
        try: pieces = W.walk_record(eid)
        except Exception: continue
        cid = info['cat']
        base = (drawer.doc['categories'].get(cid) or {}).get('proj') or {}
        if shade_skip_singleline(cid, ev.get('detail_level')): continue      # coarse ducts are single lines (viewdraw): no body in the shaded image (Revit 2022 PDF rme_basic E101 'Power Riser - North': duct strips white, ours grey 176)
        if cid == -2003500 and os.environ.get('RVT_SKIP_STACKED', '1') == '1': continue      # stacked-wall parents duplicate their child walls (grey slab over the brick facade)
        if not pieces['solids'] or (info['cls'] == 'Text3dElem' and os.environ.get('RVT_TEXT3D_MESH', '1') == '1') or (cid == -2000011 and os.environ.get('RVT_WALL_MESH', '0') == '1'):      # model text: the walker adds a 16-triangle bounding box next to the letters (Commercial 'Pharmacy' sign: a solid red slab); the reader's element mesh is the exact letter solid
            # no own B-rep solids (topography polymesh, family instances whose geometry sits in the symbol): the reader's element mesh
            try:
                import rvt_elemmesh as E
                m = E.element_mesh(drawer.f.g, eid); tr = np.asarray(m.get('tris') or [], float).reshape(-1, 3, 3)
            except Exception: tr = np.zeros((0, 3, 3))
            if len(tr):
                col = (PLANT_GREY if cid == -2001360 and os.environ.get('RVT_PLANT_GREY', '1') == '1' else ((_param_material_color(drawer, eid, mats) if os.environ.get('RVT_SITE_PARAMMAT', '1') == '1' else None) or (110, 150, 105))) if cid in SITE_CATS else ((_param_material_color(drawer, eid, mats) if os.environ.get('RVT_MESH_PARAMMAT', '1') == '1' else None) or (base.get('color') if base.get('color') and any(base.get('color')) else (170, 170, 170)))
                cc = np.tile(np.asarray(col, float), (len(tr), 1))
                try:                                          # per-triangle material of the element mesh (topography subregions: Site - Grass / Sidewalk, pads: Asphalt ...)
                    mt = m.get('mat') or []
                    if len(mt) == len(tr) and os.environ.get('RVT_MESHMAT', '1') == '1':
                        for k in set(x for x in mt if x is not None):
                            mc = (mats.get(int(k)) or {}).get('color')
                            if mc and any(mc): cc[np.asarray([x == k for x in mt])] = mc
                except Exception: pass
                mt_ = m.get('mat') or []
                MT.append(np.asarray([(-1 if x is None else int(x)) for x in mt_], int) if len(mt_) == len(tr) else np.full(len(tr), -1))
                T.append(tr); C.append(cc); A.append(np.ones(len(tr))); K.append(np.full(len(tr), cid)); EI.append(np.full(len(tr), eid))
            continue
        for s in pieces['solids']:
            if not drawer.drawable_gs(s.get('gs')): continue
            gcat = (drawer.doc['gstyles'].get(s.get('gs')) or {}).get('cat')
            if 'light source' in str((drawer.doc['categories'].get(gcat) or {}).get('name') or '').lower(): continue        # light cones are not drawn
            t = drawer._tess(s)
            if t is None or not len(t[0]): continue
            tris = t[0]; frs = t[2] if len(t) > 2 else None
            cols = np.empty((len(tris), 3)); al = np.ones(len(tris))
            gm = (drawer.doc['gstyles'].get(s.get('gs')) or {}).get('material')
            fallback = base.get('color')
            if not fallback or not any(fallback) or not base.get('material') in (None, -1) and False: fallback = (190, 190, 190)       # category pens are black: neutral grey
            if cid in SITE_CATS: fallback = PLANT_GREY if cid == -2001360 and os.environ.get('RVT_PLANT_GREY', '1') == '1' else (110, 150, 105)
            mids_ = np.full(len(tris), -1)
            for i in range(len(tris)):
                m = None; mk_ = None
                if frs is not None and i < len(frs) and frs[i] is not None:
                    try: m = mats.get(int(frs[i])); mk_ = int(frs[i]) if m is not None else None
                    except Exception: m = None
                if m is None and gm not in (None, -1): m = mats.get(gm); mk_ = gm if m is not None else None
                if m is None and cid == -2000011 and os.environ.get('RVT_WALL_EXT', '1') == '1':
                    mk_ = ext_mat.setdefault(eid, _wall_exterior_material(drawer, eid)); m = mats.get(mk_)      # faces without a material (curved ArcWall: id -1) take the wall type's exterior layer
                if m and 'light source' in str(m.get('name')).lower(): al[i] = 0.0; cols[i] = (0, 0, 0); continue        # light cones: not drawn
                col = (m or {}).get('color'); mids_[i] = -1 if (m is None or mk_ is None) else int(mk_)
                cols[i] = col if col and any(col) else fallback
                tr = (m or {}).get('transparency') or 0
                if tr: al[i] = max(0.15, 1 - float(tr))
            keep = al > 0
            if not keep.any(): continue
            MT.append(mids_[keep]); T.append(tris[keep]); C.append(cols[keep]); A.append(al[keep]); K.append(np.full(int(keep.sum()), cid)); EI.append(np.full(int(keep.sum()), eid))
    if not T: return None
    T = np.concatenate(T); C = np.concatenate(C); A = np.concatenate(A); K = np.concatenate(K); MTa = np.concatenate(MT); EIa = np.concatenate(EI)
    if len(T) > max_tris: sel = np.random.default_rng(0).choice(len(T), max_tris, replace=False); T, C, A, K, MTa, EIa = T[sel], C[sel], A[sel], K[sel], MTa[sel], EIa[sel]
    if os.environ.get('RVT_SHADE_DEBUG') == 'id':      # element id as a 24-bit colour, opaque: tools/shade_attrib.py decodes it from the sheet PDF
        C = np.stack([(EIa >> 16) & 255, (EIa >> 8) & 255, EIa & 255], 1).astype(float); A = np.ones(len(T))
    drawer._collect_mt = MTa
    res = (T, C, A, (O, X, Y, Z, c, persp), K)
    drawer._collect_cache = ((vid, max_tris), res)
    return res


def plan_image(drawer, vid, width_px=2400, max_tris=2_000_000):
    """shaded top view of a plan with a shaded visual style (Revit fills surfaces with their material colours, e.g. the Commercial site plan):
    (png, w, h) covering the view's crop rectangle, or None"""
    got = collect(drawer, vid, max_tris)
    if got is None: return None
    T, C, A, (O, X, Y, Z, c, persp), K = got
    b = c.get('bounds')
    if not b or not len(T): return None
    if os.environ.get('RVT_PLAN_PLANTING', '0') != '1':           # planting is drawn as symbol linework in Revit's plan, not as shaded foliage meshes
        keep = K != -2001360
        if keep.any(): T, C, A, K = T[keep], C[keep], A[keep], K[keep]
    v_ = drawer.doc['views'].get(vid) or {}; r_ = v_.get('range') or {}
    if r_.get('cut') is not None and r_.get('plan_view_type') != 2 and os.environ.get('RVT_PLAN_SHADE_CUT', '1') == '1':
        # a plan shows the model below its cut plane: without the cut the shaded top view looked at the roof / floor above (2020 rme_basic
        # 'Callout of Level 1 HVAC WSHP TYP' on M601: 49 % dark grey where Revit's PNG and the 2022 PDF are near white)
        T, C, A, K = _clip_attr(T, C, A, K, np.array([0.0, 0.0, 1.0]), float(r_['cut']))
        if not len(T): return None
    C = _mep_paper(drawer, v_, C, K)
    # collect() flips the stored direction for 3D views (which point at the eye); a plan's already looks down -Z after the same flip
    eye = np.array([O[0], O[1], float(T[:, :, 2].max()) + 10.0]); fwd = np.array([0.0, 0.0, -1.0])
    half = ((b[0][0] - b[0][1]) / 2, (b[1][0] - b[1][1]) / 2); ctr = ((b[0][0] + b[0][1]) / 2, (b[1][0] + b[1][1]) / 2)
    png, w, h = render(T, C, A, eye, X, Y, fwd, None, None, width_px, False, ortho_half=half, centre=ctr,
                       sky=((255, 255, 255), (255, 255, 255)), gain=np.where(K == -2001340, float(os.environ.get('RVT_PLAN_TOPOGAIN', '1.05')), float(os.environ.get('RVT_PLAN_GAIN', '1.5'))), plan=True,
                       caster=~np.isin(K, [-2001340, -2001263, -2001360, -2000032, -2001392, -2001370]), soft=np.isin(K, [-2001340, -2001263]))      # ground-level categories (topography, pads, floors, sweeps) cast no shadow      # Revit's shaded plan shows material colours x ~1.5 on horizontal faces (Commercial site: Asphalt 170 -> white, Sidewalk 140 -> 200, Grass 78/100/75 -> 121/148/110)
    return png, w, h


def _clip_attr(T, C, A, K, n, d):
    """triangles T (k,3,3) clipped to x.n <= d with per-triangle attributes carried to every piece"""
    from .viewdraw import _clip_tris_halfspace
    if not len(T): return T, C, A, K
    s_ = T @ n - d; ins = s_ <= 1e-9
    allin = ins.all(1); part = ~allin & ins.any(1)
    Ts = [T[allin]]; Cs = [C[allin]]; As = [A[allin]]; Ks = [K[allin]]
    for i in np.nonzero(part)[0]:
        pc = _clip_tris_halfspace(T[i:i + 1], n, d)
        if len(pc): Ts.append(pc); Cs.append(np.tile(C[i], (len(pc), 1))); As.append(np.full(len(pc), A[i])); Ks.append(np.full(len(pc), K[i]))
    return np.concatenate(Ts), np.concatenate(Cs), np.concatenate(As), np.concatenate(Ks)


def _mep_paper(drawer, v, C, K):
    """MEP-discipline (Mechanical / Electrical / Plumbing) plans and sections with a shaded style: the architectural / structural categories
    Revit halftones there print no surface colour (paper), only their edges. Revit 2022 / 2023 PDFs of rme_basic E101 'Power Riser - East /
    North', E301 'Section 18', M601 'Callout of Level 1 HVAC WSHP TYP' (m_surfaces 4): 0.00 coloured px, background 253 where we filled walls,
    floors and structure in their material colours; Commercial 2020 elevations (Architectural, m_surfaces 4) stay filled. RVT_MEP_SHADE_PAPER=0 off"""
    if os.environ.get('RVT_MEP_SHADE_PAPER', '1') != '1': return C
    from .viewdraw import _MEP_DISC, ARCH_STRUCT_CATS
    if v.get('discipline') not in _MEP_DISC: return C
    cats = drawer.doc['categories']
    arch = np.array([int(k) in ARCH_STRUCT_CATS or (cats.get(int(k)) or {}).get('parent') in ARCH_STRUCT_CATS for k in K], bool)
    if not arch.any(): return C
    C = np.array(C, float); C[arch] = 1000.0        # any lighting factor >= 0.26 clips to 255: paper white, still occluding what lies behind
    return C


def mep_arch_noocc(drawer, v, K):
    """RVT_MEP_ARCH_NOOCC (default on): in MEP-discipline shaded sections the architectural / structural faces (paper white, see _mep_paper) do not hide
    MEP elements behind them. Revit 2022 PDF rme_basic E301 'Section 18' prints flex duct 490596 and pipe 730453 behind the opaque brick walls 580916 / 573756
    (no overrides, openings or worksets). Returns the mask of triangles to keep, or None."""
    if os.environ.get('RVT_MEP_ARCH_NOOCC', '1') != '1' or os.environ.get('RVT_MEP_SHADE_PAPER', '1') != '1': return None
    from .viewdraw import _MEP_DISC, ARCH_STRUCT_CATS
    if v.get('discipline') not in _MEP_DISC: return None
    cats = drawer.doc['categories']
    arch = np.array([int(k) in ARCH_STRUCT_CATS or (cats.get(int(k)) or {}).get('parent') in ARCH_STRUCT_CATS for k in K], bool)
    return ~arch if arch.any() else None


def section_sky(drawer, vid):
    """background of a shaded section / elevation image: ((top rgb), (bottom rgb)), linear over the full height.
    ViewDisplayMgr.m_background m_type 257 (gradient): m_skyColor at the top of the crop fading linearly to m_backgroundColor at its bottom
    (Commercial 2020 'East' elevation, sky 171,207,226 / background 242: Revit PNG rows at 2 / 10 / 20 / 30 / 50 pct of the viewport print
    172,208,226 / 178,211,228 / 186,214,229 / 194,218,231 / 209,226,235). Other types (none, solid on sections not seen): paper white.
    RVT_SECTION_SKY=0 off"""
    white = ((255, 255, 255), (255, 255, 255))
    if os.environ.get('RVT_SECTION_SKY', '1') != '1': return white, False
    bg = view_background(drawer, vid)
    rgb = lambda c: (c & 255, (c >> 8) & 255, (c >> 16) & 255)
    if bg.get('m_type') == 257 and isinstance(bg.get('m_skyColor'), int) and isinstance(bg.get('m_backgroundColor'), int):
        return (rgb(bg['m_skyColor']), rgb(bg['m_backgroundColor'])), True
    return white, False


def section_image(drawer, vid, width_px=2400, max_tris=2_000_000):
    """shaded orthographic image of a section / elevation with a shaded visual style (Snowdon Longitudinal: cut concrete grey, steel red-brown):
    (png, w, h) covering the view's crop rectangle, or None. Geometry is cut at the view's cut plane and clipped at the far plane (viewdraw.planes);
    cut solids are two-sided shaded, so the interior behind the cut plane shows in the material colour."""
    got = collect(drawer, vid, max_tris)
    if got is None: return None
    T, C, A, (O, X, Y, Z, c, persp), K = got
    b = c.get('bounds')
    if not b or not len(T): return None
    v = drawer.doc['views'][vid]
    Zs = -Z                                                       # stored direction (towards the eye): w = (x - O) . Zs
    wc, wf, _ = drawer.planes(v, O, Zs)
    T, C, A, K = _clip_attr(T, C, A, K, Zs, float(O @ Zs + wc)) if wc is not None else (T, C, A, K)             # keep w <= cut
    if wf is not None and wf > -1e8 and len(T): T, C, A, K = _clip_attr(T, C, A, K, -Zs, float(-(O @ Zs) - wf))   # keep w >= far
    if not len(T): return None
    C = _mep_paper(drawer, v, C, K)
    keep_ = mep_arch_noocc(drawer, v, K)
    if keep_ is not None:
        T, C, A, K = T[keep_], np.asarray(C)[keep_], np.asarray(A)[keep_], np.asarray(K)[keep_]
        if not len(T): return None
    half = ((b[0][0] - b[0][1]) / 2, (b[1][0] - b[1][1]) / 2); ctr = ((b[0][0] + b[0][1]) / 2, (b[1][0] + b[1][1]) / 2)
    eye = O + Zs * (float(((T - O) @ Zs).max()) + 10.0)
    sky_, lin_ = section_sky(drawer, vid)
    flat_ = ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') == 7 and os.environ.get('RVT_SECTION_FLAT7', '1') == '1'
    # display style 7 = Consistent Colors: every face in its material colour, unlit (2022 rst_basic S201 'Longitudinal Section': Revit 247 / 127 on steel /
    # stud faces where our headlight printed 214 / 111)
    png, w, h = render(T, C, A, eye, X, Y, Z, None, None, width_px, False, ortho_half=half, centre=ctr, flat=flat_,
                       sky=sky_, horizon=lin_, gain=float(os.environ.get('RVT_SECTION_GAIN', '1.0')),
                       sun=tuple(-Z))                                  # headlight: faces towards the viewer keep the exact material colour (Revit's PDF fills Snowdon steel (72,36,33) flat)
    return png, w, h, (ctr[0] - abs(half[0]), ctr[1] - abs(half[1]), ctr[0] + abs(half[0]), ctr[1] + abs(half[1]))


def lighten_png(png, k):
    """every colour's distance from white scaled by k (alpha kept); the input unchanged when it is not a readable image"""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert('RGBA'); a_ = np.asarray(im).astype(float)
        a_[:, :, :3] = 255.0 - (255.0 - a_[:, :, :3]) * k
        bio = io.BytesIO(); Image.fromarray(np.clip(a_, 0, 255).astype(np.uint8), 'RGBA').save(bio, 'PNG'); return bio.getvalue()
    except Exception: return png


SUN_CAM = (0.57, 0.46, 0.68)      # (right, up, toward eye): altitude ~27 deg, 50 deg from the view's right toward the viewer


def view_sun_model(drawer, vid):
    """((lr, lu, le), ambient, diffuse gain) for a 3D view whose display has lighting on (ViewDisplayMgr m_lighting 1), else None.
    Fitted on Revit 2022 PDFs of rst_basic (S202 'Structure 3D box Wall' sunlight 30, S001 'Structure (Complete)' 73; display 8, ambient 0,
    sun relative to view): face colour = material x (0.74 + k x max(0, n.L)), k = 0.337 + 0.0062 x sunlight intensity; 7 face / view
    clusters within 0.032 of Revit's colour ratio. RVT_VIEW_SUN=0 keeps the old fixed sun + lighten."""
    if os.environ.get('RVT_VIEW_SUN', '1') != '1': return None
    try:
        dm = ((drawer.f.rec(vid) or {}).get('fields') or {}).get('m_pViewDisplayMgr') or {}; dm = dm.get('obj') or dm
        if dm.get('m_lighting') != 1: return None
        I = float((dm.get('m_lights') or {}).get('m_sunlightIntensity'))
    except Exception: return None
    return SUN_CAM, 0.74, 0.337 + 0.0062 * I


def ortho3d_image(drawer, vid, width_px=2400, max_tris=2_000_000, rect=None):
    """shaded image of an orthographic 3D view (isometric) covering its crop rectangle, drawn under the view's linework like section_image:
    (png, w, h, rect) or None. Revit 2022 PDF rme_basic M601 'Typical Make Up Air Isometric Detail': the ducts are filled, we drew edges only."""
    got = collect(drawer, vid, max_tris)
    if got is None: return None
    T, C, A, (O, X, Y, Z, c, persp), K = got
    b = c.get('bounds')
    if persp or not len(T) or (not b and rect is None): return None
    v = drawer.doc['views'][vid]
    T, C, A = _clip_section_box(v, T, C, A)
    if not len(T): return None
    if rect is not None:            # uncropped view: the rectangle its linework covers (view u / v feet)
        half = ((rect[2] - rect[0]) / 2, (rect[3] - rect[1]) / 2); ctr = ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)
    else:
        half = ((b[0][0] - b[0][1]) / 2, (b[1][0] - b[1][1]) / 2); ctr = ((b[0][0] + b[0][1]) / 2, (b[1][0] + b[1][1]) / 2)
    Zs = -Z
    eye = O + Zs * (float(((T - O) @ Zs).max()) + 10.0)
    vs = view_sun_model(drawer, vid)
    png, w, h = render(T, C, A, eye, X, Y, Z, None, None, width_px, False, ortho_half=half, centre=ctr, sky=((255, 255, 255), (255, 255, 255)), view_sun=vs)
    k = float(os.environ.get('RVT_ORTHO3D_LIGHT', '0.45'))
    if k < 1.0 and vs is None and not os.environ.get('RVT_SHADE_DEBUG'):
        # Revit's PDF shading of isometrics is much lighter than our lit material colour: distance from white x 0.45 (rme M601 ducts 190 / 177 vs
        # 85 / 61; rst_basic S001 piles 210 vs 155, pile cap 160 vs 89)
        png = lighten_png(png, k)
    return png, w, h, (ctr[0] - abs(half[0]), ctr[1] - abs(half[1]), ctr[0] + abs(half[0]), ctr[1] + abs(half[1]))


def is_shaded_section(v):
    """section / elevation drawn with a shaded style (ViewDisplayMgr.m_model.m_surfaces 3..7; 7 = Snowdon 2024 Longitudinal, whose Revit export is filled)"""
    return v.get('kind') == 'section' and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') in (3, 4, 5, 6, 7)


def is_shaded_plan(v):
    """plan drawn with a shaded style (ViewDisplayMgr.m_model.m_surfaces 3..6)"""
    return v.get('kind') == 'plan' and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') in (3, 4, 5, 6)


def is_shaded(v):
    """3D view drawn with a shaded style (ViewDisplayMgr.m_model.m_surfaces: 2 = hidden line, 4 = shading / realistic; 7 as in sections: Revit 2024 PDF
    Snowdon Site G100 'Cover Sheet View' is filled; 8 = realistic with edges: Revit 2022 PDF rst_basic S202 'Structure 3D box Wall' is filled)"""
    return v.get('kind') == '3d' and ((v.get('display') or {}).get('m_model') or {}).get('m_surfaces') in ((3, 4, 5, 6, 7) if os.environ.get('RVT_SHADE7_3D', '1') == '1' else (3, 4, 5, 6)) + ((8,) if os.environ.get('RVT_SHADE8_3D', '1') == '1' else ())


def view_svg(drawer, vid, width_px=1600):
    """standalone drawing of a shaded 3D view: an SVG holding the shaded image at the crop's aspect (paper mm 200 wide)"""
    import base64
    r = view_image(drawer, vid, width_px)
    if not r: return None
    png, w, h = r; mm = 200.0; hh = mm * h / w
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="%.1fmm" viewBox="0 0 %.3f %.3f"><rect width="100%%" height="100%%" fill="#fff"/>'
            '<image x="0" y="0" width="%.3f" height="%.3f" href="data:image/png;base64,%s" preserveAspectRatio="none"/></svg>\n' % (mm, hh, mm, hh, mm, hh, base64.b64encode(png).decode()))


def persp_lines(drawer, vid, width_px=1600, max_tris=2_000_000):
    """hidden-line drawing of a perspective 3D view (Revit's 'Hidden Line' style, e.g. a section perspective): the visible feature and
    silhouette edges of the view's geometry, clipped by an active section box. Returns (segments, crop) with segments = [(p0, p1, pen)] in the
    tangent plane (x / depth, y / depth), crop = (xmin, ymin, xmax, ymax) of the crop region in the same units, or None.
    Hidden-line removal is the ordinary depth buffer with w = 1 / depth: perspective maps planes to planes and lines to lines in (x/d, y/d, 1/d)."""
    from .viewdraw import _feature_edges, _silhouette_edges, _clip_tris_halfspace
    from .hlr import DepthBuffer
    got = collect(drawer, vid, max_tris)
    if got is None: return None
    T, _C, _A, (O, X, Y, Z, c, persp), K = got
    v = drawer.doc['views'][vid]
    sb = v.get('section_box') or {}
    if sb.get('on'):                                              # section box: keep what lies inside it (triangles are cut at its planes)
        o = np.asarray(sb['origin'], float); B = np.asarray(sb['basis'], float)
        for i in range(3):
            hi, lo = sb['bounds'][i]
            n = B[i]
            T = _clip_tris_halfspace(T, n, float(o @ n + hi)); T = _clip_tris_halfspace(T, -n, float(-(o @ n + lo)))
            if not len(T): return [], None
        K = np.zeros(len(T), int)                                  # (clipping loses the per-triangle category: pens fall back to the default)
    rel = T - O
    Xc = rel @ X; Yc = rel @ Y; Dc = rel @ Z
    keep = (Dc > 0.1).all(1)
    Xc, Yc, Dc, Tw = Xc[keep], Yc[keep], Dc[keep], T[keep]
    if not len(Tw): return [], None
    P = np.stack([Xc / Dc, Yc / Dc, 1.0 / Dc], axis=2)            # (n,3,3): tangent x, tangent y, 1/depth
    b = c['bounds']; pd = c.get('proj_dist') or 0.1
    crop = (b[0][1] / pd, b[1][1] / pd, b[0][0] / pd, b[1][0] / pd)
    # edge candidates: B-rep / sharp edges (world space, mapped through the same projection) plus silhouettes (opposite facing in the image)
    def proj(E):
        r = E - O
        d = r @ Z
        return np.stack([(r @ X) / d, (r @ Y) / d, 1.0 / d], axis=-1)
    Ew = _feature_edges(Tw)
    ok = ((Ew - O) @ Z > 0.1).all(1) if len(Ew) else np.zeros(0, bool)
    E1 = proj(Ew[ok]) if ok.any() else np.zeros((0, 2, 3))
    E2 = _silhouette_edges(P)
    E = np.concatenate([E1, E2]) if len(E2) else E1
    if not len(E): return [], crop
    px = max((crop[2] - crop[0]), (crop[3] - crop[1])) / width_px
    db = DepthBuffer(crop[0], crop[1], crop[2], crop[3], px)
    db.add(P)
    eps = 0.5e-4
    vis = db.visible_parts(E, eps)
    pens = (drawer.doc.get('pens') or {}).get('perspective') or []
    pen_mm = pens[1] if len(pens) > 1 else 0.18
    return [(p0[:2], p1[:2], pen_mm) for p0, p1 in vis], crop
