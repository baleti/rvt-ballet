"""stroke_compare.py REVIT.pdf OURS.pdf [--json] [--tol PT]
Line-weight judge: compares the vector strokes of Revit's own sheet PDF with ours, matched by geometry, so a line-weight / colour / dash rule
can be measured directly instead of through ink P/R (which barely moves when a 0.1 mm line becomes 0.18 mm at 150 dpi).
Every stroked segment (lines, Bezier chords, rectangles, quads) is sampled every STEP pt; a Revit sample matches the nearest of our samples within
--tol pt (default 0.71 pt = 0.25 mm) whose direction is within 12 degrees (dots / very short dashes match any direction). A global shift is estimated
first (median offset of direction-free nearest matches). Output, length weighted (pt of Revit stroke):
  matched / missing (Revit only) / extra (ours only), and for matched length: width equal (|dw| <= 0.03 pt), ours thinner, ours thicker, colour equal;
  w_any / col_any: width / colour equal against ANY in-tolerance direction-compatible stroke of ours (overlaps / crossings of two colours);
  confusion: Revit width -> our width (top pairs by length).
Fills are ignored (judged by ink P/R) except round-capped dash capsules, read back as strokes."""
import sys, math, json, collections
import numpy as np, pymupdf
from scipy.spatial import cKDTree

STEP = 1.0
ANG = math.radians(12)


def capsules(g):
    """centre lines of round-capped dashes: Chromium writes a dashed stroke as a FILLED path of capsules (2 long lines + curved caps)"""
    subs, cur, end = [], [], None
    for it in g['items']:
        if it[0] not in 'lc': return []
        if end is not None and abs(it[1] - end) > 1e-3: subs.append(cur); cur = []
        cur.append(it); end = it[-1]
    if cur: subs.append(cur)
    out = []
    for sub in subs:
        ls = [it for it in sub if it[0] == 'l' and abs(it[2] - it[1]) > 1e-3]
        if not ls or not any(it[0] == 'c' for it in sub): continue
        a, b = max(((it[1], it[2]) for it in ls), key=lambda q: abs(q[1] - q[0]))
        L = abs(b - a); dx, dy = (b.x - a.x) / L, (b.y - a.y) / L
        pts = [q for it in sub for q in it[1:]]
        t = [(q.x - a.x) * dx + (q.y - a.y) * dy for q in pts]; n = [-(q.x - a.x) * dy + (q.y - a.y) * dx for q in pts]
        w = max(n) - min(n)
        if not 0.15 <= w <= 8 or len(sub) > 14: continue
        m = (max(n) + min(n)) / 2; t0, t1 = min(t) + w / 2, max(t) - w / 2
        if t1 < t0: continue
        out.append((a.x + dx * t0 - dy * m, a.y + dy * t0 + dx * m, a.x + dx * t1 - dy * m, a.y + dy * t1 + dx * m, w))
    return out


def segments(path, page=0):
    """[(x0, y0, x1, y1, width_pt, (r, g, b), dashed)] of every stroked path item"""
    out = []
    for g in pymupdf.open(path)[page].get_drawings():
        if g.get('type') == 'f':
            fc = tuple(int(round(255 * c)) for c in (g.get('fill') or (0, 0, 0))[:3])
            out += [(x0, y0, x1, y1, w, fc, False) for x0, y0, x1, y1, w in capsules(g)]
        if 's' not in (g.get('type') or ''): continue
        w = float(g.get('width') or 0.0); col = tuple(int(round(255 * c)) for c in (g.get('color') or (0, 0, 0))[:3])
        da = g.get('dashes') or ''; dashed = bool(da) and da.strip() not in ('[] 0', '[]0', '[ ] 0')
        def L(a, b): out.append((a.x, a.y, b.x, b.y, w, col, dashed))
        for it in g['items']:
            k = it[0]
            if k == 'l': L(it[1], it[2])
            elif k == 'c':
                p0, p1, p2, p3 = it[1:5]; prev = p0
                for t in np.linspace(0, 1, 9)[1:]:
                    q = p0 * (1 - t) ** 3 + p1 * 3 * t * (1 - t) ** 2 + p2 * 3 * t * t * (1 - t) + p3 * t ** 3; L(prev, q); prev = q
            elif k == 're':
                r = it[1]; L(r.tl, r.tr); L(r.tr, r.br); L(r.br, r.bl); L(r.bl, r.tl)
            elif k == 'qu':
                q = it[1]; L(q.ul, q.ur); L(q.ur, q.lr); L(q.lr, q.ll); L(q.ll, q.ul)
    return out


def sample(segs):
    """points (N, 2), per-point: width, colour index, direction (rad mod pi, nan for dots), length weight, dashed"""
    P, W, C, A, Wt, D = [], [], [], [], [], []
    cols = {}
    for x0, y0, x1, y1, w, col, dashed in segs:
        L = math.hypot(x1 - x0, y1 - y0); n = max(1, int(math.ceil(L / STEP)))
        t = (np.arange(n) + 0.5) / n
        P.append(np.c_[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
        W.append(np.full(n, w)); C.append(np.full(n, cols.setdefault(col, len(cols))))
        A.append(np.full(n, math.atan2(y1 - y0, x1 - x0) % math.pi if L > 1.0 else np.nan))
        Wt.append(np.full(n, max(L, 0.3) / n)); D.append(np.full(n, dashed))
    if not P: return None
    inv = {v: k for k, v in cols.items()}
    return dict(p=np.vstack(P), w=np.concatenate(W), c=np.concatenate(C).astype(int), a=np.concatenate(A), wt=np.concatenate(Wt),
                d=np.concatenate(D), cols=inv)


def _match(S, T, tol, shift=(0.0, 0.0), k=6, same=None):
    """for every sample of S: index of a matching sample of T (direction-compatible, within tol) or -1; same(ii, tj) -> bool narrows candidates"""
    tree = cKDTree(T['p']); dist, idx = tree.query(S['p'] + np.asarray(shift), k=k, distance_upper_bound=tol)
    out = np.full(len(S['p']), -1)
    for j in range(k):
        ok = (out < 0) & np.isfinite(dist[:, j])
        if not ok.any(): break
        ii = np.where(ok)[0]; tj = idx[ii, j]
        da = np.abs(S['a'][ii] - T['a'][tj]); da = np.minimum(da, math.pi - da)
        good = np.isnan(da) | (da <= ANG)
        if same is not None: good &= same(ii, tj)
        out[ii[good]] = tj[good]
    return out


def _on_page(S, path, page=0):
    """samples inside the page only: Revit's PDFs keep viewport content that lies off the sheet (2023 rst_advanced S164618: 70 pct of its
    stroke length at y < 0), which no one sees"""
    if S is None: return None
    r = pymupdf.open(path)[page].rect; p = S['p']
    k = (p[:, 0] >= r.x0 - 1) & (p[:, 0] <= r.x1 + 1) & (p[:, 1] >= r.y0 - 1) & (p[:, 1] <= r.y1 + 1)
    if k.all(): return S
    if not k.any(): return None
    return dict({n: S[n][k] for n in ('p', 'w', 'c', 'a', 'wt', 'd')}, cols=S['cols'])


def raster_share(path, page=0):
    """share of the page covered by images: Revit 2022+ rasterises the whole sheet into tiles when it holds a shaded view, so its strokes
    are only the vector overlay and 'extra' is meaningless there"""
    p = pymupdf.open(path)[page]; A = abs(p.rect)
    return min(1.0, sum(abs(pymupdf.Rect(i['bbox']) & p.rect) for i in p.get_image_info()) / max(A, 1e-9))


def compare(revit_pdf, ours_pdf, tol=0.71):
    rs = raster_share(revit_pdf)
    r = _compare(revit_pdf, ours_pdf, tol); r['raster'] = round(rs, 3)
    return r


def _compare(revit_pdf, ours_pdf, tol):
    R = _on_page(sample(segments(revit_pdf)), revit_pdf); O = _on_page(sample(segments(ours_pdf)), ours_pdf)
    if R is None or O is None: return {'error': 'no strokes', 'revit_n': 0 if R is None else len(R['p']), 'ours_n': 0 if O is None else len(O['p'])}
    # global shift: median offset of direction-free nearest matches within 3 pt
    d, i = cKDTree(O['p']).query(R['p'], distance_upper_bound=3.0); ok = np.isfinite(d)
    shift = tuple(np.median(O['p'][i[ok]] - R['p'][ok], axis=0)) if ok.sum() > 50 else (0.0, 0.0)
    m = _match(R, O, tol, shift)
    # colour judged apart: a line counts as colour-equal when ANY direction-compatible stroke of ours within tol has its colour (overlaps, crossings)
    rc = np.array([R['cols'][i] for i in range(len(R['cols']))]); oc = np.array([O['cols'][i] for i in range(len(O['cols']))])
    mc = _match(R, O, tol, shift, k=24, same=lambda ii, tj: (rc[R['c'][ii]] == oc[O['c'][tj]]).all(axis=1))
    mw = _match(R, O, tol, shift, k=24, same=lambda ii, tj: np.abs(R['w'][ii] - O['w'][tj]) <= 0.03)      # width judged apart, as colour
    back = _match(O, R, tol, (-shift[0], -shift[1]))
    hit = m >= 0; tot = R['wt'].sum()
    wr = R['w'][hit]; wo = O['w'][m[hit]]; wt = R['wt'][hit]
    eq = np.abs(wo - wr) <= 0.03
    ceq = np.array([R['cols'][a] == O['cols'][b] for a, b in zip(R['c'][hit], O['c'][m[hit]])], bool) if hit.any() else np.zeros(0, bool)
    conf = collections.Counter()
    for a, b, w in zip(np.round(wr, 2), np.round(wo, 2), wt): conf[(float(a), float(b))] += float(w)
    miss = collections.Counter()
    for a, w in zip(np.round(R['w'][~hit], 2), R['wt'][~hit]): miss[float(a)] += float(w)
    extra = collections.Counter()
    for a, w in zip(np.round(O['w'][back < 0], 2), O['wt'][back < 0]): extra[float(a)] += float(w)
    ml = wt.sum()
    return {'revit_len': round(float(tot)), 'ours_len': round(float(O['wt'].sum())), 'shift_pt': [round(float(s), 2) for s in shift],
            'matched': round(float(ml / max(tot, 1e-9)), 4), 'extra': round(float(O['wt'][back < 0].sum() / max(O['wt'].sum(), 1e-9)), 4),
            'w_equal': round(float(wt[eq].sum() / max(ml, 1e-9)), 4), 'w_thinner': round(float(wt[wo < wr - 0.03].sum() / max(ml, 1e-9)), 4),
            'w_thicker': round(float(wt[wo > wr + 0.03].sum() / max(ml, 1e-9)), 4),
            'w_any': round(float(R['wt'][hit & (mw >= 0)].sum() / max(ml, 1e-9)), 4), 'col_any': round(float(R['wt'][hit & (mc >= 0)].sum() / max(ml, 1e-9)), 4), 'col_equal': round(float(wt[ceq].sum() / max(ml, 1e-9)), 4) if len(ceq) else None,
            'confusion': [[a, b, round(100 * v / max(ml, 1e-9), 2)] for (a, b), v in conf.most_common(14)],
            'missing_by_w': [[a, round(100 * v / max(tot, 1e-9), 2)] for a, v in miss.most_common(8)],
            'extra_by_w': [[a, round(100 * v / max(O['wt'].sum(), 1e-9), 2)] for a, v in extra.most_common(8)]}


if __name__ == '__main__':
    a = sys.argv[1:]; tol = float(a[a.index('--tol') + 1]) if '--tol' in a else 0.71
    r = compare(a[0], a[1], tol)
    if '--json' in a: print(json.dumps(r))
    else:
        for k, v in r.items():
            if k in ('confusion', 'missing_by_w', 'extra_by_w'):
                print(k); [print('   ', *row) for row in v]
            else: print(k, v)
