"""view drawing (view coordinates, model feet) -> standalone SVG at the view scale (paper mm)"""
import html
import numpy as np
from .decode import FT_MM, color


def _rgb(c): return '#%02x%02x%02x' % tuple(int(a) for a in (c or [0, 0, 0])[:3])


def bounds(prims):
    pts = []
    for p in prims:
        if p.get('pts'): pts += p['pts']
        for l in p.get('loops') or []: pts += l
        for s in p.get('segs') or []: pts += s
    if not pts: return None
    P = np.asarray(pts, float)[:, :2]
    return P.min(0), P.max(0)


def body(prims, scale, tx, layer_order=('symbolic_fill', 'cut_fill', 'projection', 'cut', 'symbolic')):
    """svg elements; tx(u, v) -> paper mm (x, y)"""
    out = []
    def D(pts): return ' '.join(('M' if i == 0 else 'L') + '%.3f %.3f' % tx(*p[:2]) for i, p in enumerate(pts))
    def stroke(st):
        dash = ' stroke-dasharray="%s"' % ','.join('%.2f' % d for d in st['dash']) if st.get('dash') else ''
        return 'fill="none" stroke="%s" stroke-width="%.3f"%s stroke-linecap="round" stroke-linejoin="round"' % (_rgb(st['rgb']), max(st['w'], 0.05), dash)
    order = {k: i for i, k in enumerate(layer_order)}
    for p in sorted(prims, key=lambda p: order.get(p.get('layer'), 99)):
        e = ' data-e="%s"' % p.get('elem')
        if p['t'] == 'line': out.append('<path d="%s" %s%s/>' % (D(p['pts']), stroke(p['style']), e))
        elif p['t'] == 'segs': out.append('<path d="%s" %s%s/>' % (' '.join(D(s) for s in p['segs']), stroke(p['style']), e))
        elif p['t'] == 'cut':
            closed = [l for l in p['loops'] if len(l) > 3 and np.allclose(l[0], l[-1], atol=1e-6)]
            if closed and p.get('fill'): out.append('<path d="%s" fill="%s" fill-rule="evenodd" stroke="none"%s/>' % (' '.join(D(l) + ' Z' for l in closed), _rgb(p['fill']), e))
            out.append('<path d="%s" %s%s/>' % (' '.join(D(s) for s in p['segs']), stroke(p['style']), e))
        elif p['t'] == 'fill':
            c = color(p['color']) if isinstance(p.get('color'), int) else p.get('color')
            out.append('<path d="%s" fill="%s" fill-rule="evenodd" stroke="none"%s/>' % (' '.join(D(l) + ' Z' for l in p['loops']), _rgb(c) if c else '#888', e))
    return out


def view_svg(drawing, scale, margin_mm=5):
    b = bounds(drawing['prims'])
    if b is None: return '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"/>'
    (u0, v0), (u1, v1) = b
    k = FT_MM / scale
    W = (u1 - u0) * k + 2 * margin_mm; H = (v1 - v0) * k + 2 * margin_mm
    tx = lambda u, v: ((u - u0) * k + margin_mm, (v1 - v) * k + margin_mm)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="%.1fmm" viewBox="0 0 %.3f %.3f"><rect width="100%%" height="100%%" fill="#fff"/>\n' % (W, H, W, H)
            + '\n'.join(body(drawing['prims'], scale, tx)) + '\n</svg>\n')
