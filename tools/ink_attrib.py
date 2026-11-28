"""ink_attrib.py REVIT.pdf OURS.svg [--ours OURS.pdf] [--rvt FILE.rvt] [--tile MM] [--top N] [--json OUT]
Numeric 'where and what' judge for one sheet (no image reading): ink masks at 150 dpi as tools/sheet_oracle_compare.py
(gray < 200, tolerance 0.25 mm, best global shift), then
  extra   = our ink with no Revit ink within tolerance, attributed to the element that drew it: the sheet SVG is re-coloured with one exact
            colour per data-e element (no-id prims get one code per viewport and kind: text / line / fill / image), printed through the same
            Chromium PDF path and rasterised without anti-aliasing, so each pixel carries its element;
  missing = Revit ink with no ours within tolerance, attributed to the nearest labelled pixel of ours (its viewport) within 15 mm.
Output: totals by category (with --rvt) / class / element / viewport, and the worst tiles (page mm x y w h) with their top labels."""
import sys, os, re, json, argparse, tempfile, collections
import numpy as np, pymupdf
from scipy.ndimage import binary_dilation, distance_transform_edt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
from sheet_oracle_compare import ST, best_shift

DPI = 150
TAG = re.compile(r'<(/?)([a-zA-Z]+)([^>]*?)(/?)>')


def enc(k):
    """code k (1 .. 2^18 - 2) -> colour with 6 bits per channel at 4 v + 1: robust to the PDF writer's colour rounding (#000001 prints black)"""
    return '#%02x%02x%02x' % tuple(4 * ((k >> s) & 63) + 1 for s in (12, 6, 0))


def dec_lab(a):
    """label raster (RGB) -> code per pixel (0 = white / unlabelled)"""
    q = np.clip((a[..., :3].astype(np.int64) - 1 + 2) // 4, 0, 63)
    k = (q[..., 0] << 12) | (q[..., 1] << 6) | q[..., 2]
    k[(a[..., :3] >= 250).all(-1)] = 0
    return k


WHITE = re.compile(r'\s(fill|stroke)="(#fff|#ffffff|white|rgb\(255, ?255, ?255\))"', re.I)


def recolour(svg):
    """(svg text with exact id colours, {code: (eid or None, view, kind)})"""
    codes, rev = {}, {}
    def code(key):
        if key not in rev:
            k = len(rev) + 1; rev[key] = k; codes[k] = key
        return enc(rev[key])
    stack = []; out = []; pos = 0; in_defs = 0
    for m in TAG.finditer(svg):
        out.append(svg[pos:m.start()]); pos = m.end()
        close, name, attrs, selfc = m.groups()
        if close:
            if name == 'g' and stack: stack.pop()
            if name in ('defs', 'clipPath', 'pattern', 'mask'): in_defs -= 1
            out.append(m.group(0)); continue
        if name == 'g':
            mv = re.search(r'data-view="(\d+)"', attrs); stack.append(int(mv.group(1)) if mv else (stack[-1] if stack else None))
            attrs = re.sub(r'\s(opacity|fill-opacity|stroke-opacity)="[^"]*"', '', attrs)
            out.append('<%s%s%s>' % (name, attrs, selfc)); continue
        if name in ('defs', 'clipPath', 'pattern', 'mask') and not selfc: in_defs += 1
        if in_defs or name in ('svg', 'tspan', 'clipPath', 'defs'):
            if name == 'svg': attrs += ' shape-rendering="crispEdges" text-rendering="optimizeSpeed"'
            out.append('<%s%s%s>' % (name, attrs, selfc)); continue
        view = stack[-1] if stack else None
        me = re.search(r'data-e="(-?\d+)"', attrs); eid = int(me.group(1)) if me else None
        kind = {'text': 'text', 'image': 'image'}.get(name) or ('fill' if re.search(r'stroke="none"', attrs) else 'line')
        attrs = re.sub(r'\s(opacity|fill-opacity|stroke-opacity)="[^"]*"', '', attrs)
        attrs = WHITE.sub(lambda m_: ' %s="#ffffff"' % m_.group(1), attrs)      # masking / background whites stay white (no ink, still cover)
        if name != 'image' and not re.search(r'\s(fill|stroke)="(?!none|#ffffff)', attrs) and not (name == 'text' and ' fill=' not in attrs):
            out.append('<%s%s%s>' % (name, attrs, selfc)); continue      # white only: draws no ink, needs no code
        c = code((eid, view, kind) if eid is None else (eid, view, 'e'))
        if name == 'image':
            g = {k: v for k, v in re.findall(r'\s(x|y|width|height|transform)="([^"]*)"', attrs)}
            out.append('<rect %s fill="%s"/>' % (' '.join('%s="%s"' % kv for kv in g.items()), c)); continue
        attrs = re.sub(r'\sstroke="(?!none|#ffffff)[^"]*"', ' stroke="%s"' % c, attrs)
        attrs = re.sub(r'\sfill="(?!none|#ffffff)[^"]*"', ' fill="%s"' % c, attrs)
        if name in ('text', 'rect', 'polygon', 'circle', 'ellipse') and ' fill=' not in attrs: attrs += ' fill="%s"' % c
        out.append('<%s%s%s>' % (name, attrs, selfc))
    out.append(svg[pos:])
    return ''.join(out), codes


def raster(pdf, aa=True):
    if pdf.lower().endswith('.png'):       # Revit 2020 / 2021 oracles: 150 dpi image exports
        pm = pymupdf.Pixmap(pdf)
        if pm.alpha: pm = pymupdf.Pixmap(pm, 0)
        return np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)
    pymupdf.TOOLS.set_aa_level(8 if aa else 0)
    d = pymupdf.open(pdf); pm = d[0].get_pixmap(dpi=DPI, alpha=False)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)
    pymupdf.TOOLS.set_aa_level(8)
    return a


def mask(a):
    g = a if a.ndim == 2 else (a[..., :3].astype(np.float32) @ [0.299, 0.587, 0.114])
    return g < 200


def model_lookup(rvt):
    """eid -> {'cls', 'cat'} for one model (decoded once)"""
    from rvtsheets.decode import Decoder
    from rvtsheets.visibility import Visibility
    dec = Decoder(rvt); doc = dec.doc(); vis = Visibility(dec, doc)
    from rvtsheets.reader import ob
    def f(eid):
        e = vis.info.info.get(eid) or {}
        r = dec.f.rec(eid); fl = (r or {}).get('fields', {}) or {}; tn = None
        try:
            sk = 'm_symbolId' if fl.get('m_symbolId') is not None else 'm_masterSymbolId'; sid = dec.f.eid(fl.get(sk)) if fl.get(sk) is not None else None
            sr = dec.f.rec(sid) if sid is not None else None
            tn = (ob((sr or {}).get('fields', {}).get('m_symbolInfo')) or {}).get('m_name')
        except Exception: pass
        return {'cls': e.get('cls'), 'cat': (doc['categories'].get(e.get('cat')) or {}).get('name') or str(e.get('cat')), 'type': tn}
    return f


def main(argv, rvt_lookup=None):
    ap = argparse.ArgumentParser(); ap.add_argument('revit'); ap.add_argument('svg'); ap.add_argument('--ours'); ap.add_argument('--rvt')
    ap.add_argument('--tile', type=float, default=50.0); ap.add_argument('--top', type=int, default=12); ap.add_argument('--json')
    a = ap.parse_args(argv)
    if rvt_lookup is not None: a.rvt = rvt_lookup
    from rvtsheets._vendor.rvtplat import render as R
    td = tempfile.mkdtemp(prefix='inkattr')
    svg = open(a.svg, encoding='utf-8').read()
    ours = a.ours
    if not ours: ours = R.svg_to_pdf(a.svg, os.path.join(td, 'ours.pdf'))
    idsvg, codes = recolour(svg); f_ = os.path.join(td, 'id.svg'); open(f_, 'w', encoding='utf-8').write(idsvg)
    lab = dec_lab(raster(R.svg_to_pdf(f_, os.path.join(td, 'id.pdf')), aa=False))
    lab[~np.isin(lab, list(codes))] = 0
    Rv = mask(raster(a.revit)); Ou = mask(raster(ours))
    h = min(Rv.shape[0], Ou.shape[0], lab.shape[0]); w = min(Rv.shape[1], Ou.shape[1], lab.shape[1])
    Rv, Ou, lab = Rv[:h, :w], Ou[:h, :w], lab[:h, :w]
    dx, dy, Ps, Rs = best_shift(Ou, Rv)
    Ou = np.roll(Ou, (dy, dx), (0, 1)); lab = np.roll(lab, (dy, dx), (0, 1))
    extra = Ou & ~binary_dilation(Rv, ST); missing = Rv & ~binary_dilation(Ou, ST)
    # every pixel -> nearest labelled pixel (labels where we drew); extra uses it within 3 px, missing within 15 mm
    dist, (iy, ix) = distance_transform_edt(lab == 0, return_indices=True)
    near = lab[iy, ix]
    ext_lab = np.where(dist <= 3, near, 0)[extra]; mis_lab = np.where(dist <= 15 / 25.4 * DPI, near, 0)[missing]
    info = {}
    if a.rvt:
        lookup = a.rvt if callable(a.rvt) else model_lookup(a.rvt)
        for k, (eid, v, kind) in codes.items():
            if eid is not None: info[eid] = lookup(eid)
    def key_cat(k):
        if k == 0: return '(none)'
        eid, v, kind = codes[k]
        if eid is None: return '(no id %s)' % kind
        i = info.get(eid); return ('%s / %s' % (i['cat'], i['cls'])) if i else '(elem)'
    px_mm2 = (25.4 / DPI) ** 2
    def tally(labs, fn):
        c = collections.Counter()
        for k, n in zip(*np.unique(labs, return_counts=True)): c[fn(int(k))] += int(n)
        return c
    res = {'shift_px': [int(dx), int(dy)], 'P': round(float(Ps), 4), 'R': round(float(Rs), 4), 'ink_ours': int(Ou.sum()), 'ink_revit': int(Rv.sum()),
           'extra_px': int(extra.sum()), 'missing_px': int(missing.sum())}
    res['extra_by_cat'] = tally(ext_lab, key_cat).most_common(15)
    res['extra_by_elem'] = [(codes[k][0] if k else None, codes[k][2] if k else None, n) for k, n in tally(ext_lab, lambda k: k).most_common(15)]
    def key_type(k):
        if k == 0 or codes[k][0] is None: return key_cat(k)
        i = info.get(codes[k][0]); return ('%s / %s' % (i['cat'], i.get('type'))) if i else '(elem)'
    all_lab = np.where(dist <= 3, near, 0)[Ou]
    ic = tally(all_lab, key_cat); res['ink_by_cat'] = ic.most_common(40); ec = tally(ext_lab, key_cat)
    res['extra_share_by_cat'] = sorted(((k, ec[k], ic[k], round(ec[k] / max(ic[k], 1), 3)) for k in ec), key=lambda t: -t[1])[:25]
    res['extra_by_type'] = tally(ext_lab, key_type).most_common(25)
    res['extra_by_elem'] = [(codes[k][0] if k else None, codes[k][2] if k else None, n) for k, n in tally(ext_lab, lambda k: k).most_common()]
    res['extra_by_view'] = tally(ext_lab, lambda k: codes[k][1] if k else None).most_common(10)
    res['missing_by_view'] = tally(mis_lab, lambda k: codes[k][1] if k else None).most_common(10)
    res['missing_by_nearcat'] = tally(mis_lab, key_cat).most_common(10)
    T = max(1, int(round(a.tile / 25.4 * DPI))); tiles = []
    for y0 in range(0, h, T):
        for x0 in range(0, w, T):
            e_ = extra[y0:y0 + T, x0:x0 + T]; m_ = missing[y0:y0 + T, x0:x0 + T]; ne, nm = int(e_.sum()), int(m_.sum())
            if ne + nm == 0: continue
            le = lab[y0:y0 + T, x0:x0 + T][e_]; ce = tally(np.where(dist[y0:y0 + T, x0:x0 + T][e_] <= 3, near[y0:y0 + T, x0:x0 + T][e_], 0), key_cat).most_common(2)
            cm = tally(np.where(dist[y0:y0 + T, x0:x0 + T][m_] <= 15 / 25.4 * DPI, near[y0:y0 + T, x0:x0 + T][m_], 0), key_cat).most_common(2)
            mm = 25.4 / DPI
            tiles.append({'x': round(x0 * mm), 'y': round(y0 * mm), 'w': round(T * mm), 'h': round(T * mm), 'extra': ne, 'missing': nm, 'extra_top': ce, 'missing_near': cm, '_px': (x0, y0)})
    tiles.sort(key=lambda t: -(t['extra'] + t['missing'])); res['tiles'] = tiles[:a.top]
    for t in res['tiles']:
        # local displacement: best shift of our ink inside the tile (+-20 px = 3.4 mm); 'left' = wrong + missing px after it
        x0, y0 = t.pop('_px'); pad = 20
        Ot = Ou[max(0, y0 - pad):y0 + T + pad, max(0, x0 - pad):x0 + T + pad]; Rt = Rv[max(0, y0 - pad):y0 + T + pad, max(0, x0 - pad):x0 + T + pad]
        Rd = binary_dilation(Rt, ST); best = (-1, 0, 0)
        for sy in range(-pad, pad + 1, 2):
            for sx in range(-pad, pad + 1, 2):
                o_ = np.roll(Ot, (sy, sx), (0, 1)); sc_ = (o_ & Rd).sum() - (o_ & ~Rd).sum()
                if sc_ > best[0]: best = (sc_, sx, sy)
        o_ = np.roll(Ot, (best[2], best[1]), (0, 1))
        t['local_shift_px'] = [int(best[1]), int(best[2])]
        t['left_after_shift'] = int((o_ & ~binary_dilation(Rt, ST)).sum() + (Rt & ~binary_dilation(o_, ST)).sum())
        t['left_before'] = int((Ot & ~Rd).sum() + (Rt & ~binary_dilation(Ot, ST)).sum())
    if a.json: json.dump(res, open(a.json, 'w'), indent=1)
    print('P %.4f R %.4f shift %s ink ours %d revit %d | extra %d px, missing %d px' % (res['P'], res['R'], res['shift_px'], res['ink_ours'], res['ink_revit'], res['extra_px'], res['missing_px']))
    for nm in ('extra_by_cat', 'extra_by_type', 'extra_by_view', 'missing_by_view', 'missing_by_nearcat'):
        print(nm + ':', '; '.join('%s %d' % (k, n) for k, n in res[nm][:8]))
    print('extra_share_by_cat (extra px, our px, share):', '; '.join('%s %d/%d %.2f' % t for t in res['extra_share_by_cat'][:12]))
    print('extra_by_elem:', '; '.join('%s/%s %d' % (e, k, n) for e, k, n in res['extra_by_elem'][:10]))
    for t in res['tiles']:
        print('tile x %4d y %4d w %d: extra %6d %s | missing %6d near %s | shift %s: %d -> %d' % (t['x'], t['y'], t['w'], t['extra'], ', '.join('%s %d' % kv for kv in t['extra_top']), t['missing'], ', '.join('%s %d' % kv for kv in t['missing_near']), t['local_shift_px'], t['left_before'], t['left_after_shift']))
    return res


if __name__ == '__main__':
    main(sys.argv[1:])
