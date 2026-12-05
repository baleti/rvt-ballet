"""pen_hist.py REVIT.pdf OURS.pdf [--box X0 Y0 X1 Y1 (mm)] [--view VIEWID --svg OURS.svg]
Stroke length (mm) by line width (pt), Revit vs ours, inside a page box (or a viewport's clip rectangle from our sheet SVG).
Lines, Bezier chords and rectangles; dashes counted by their drawn (on) length when the PDF carries a dash array."""
import sys, argparse, collections, re, math
import pymupdf

MM = 25.4 / 72


def hist(pdf, box, dedup=True):
    """stroke length (mm) per width; identical segments (same width, end points to 0.01 pt, either direction) count once: Revit's PDFs repeat
    some strokes many times (2022 rst_basic S206 South: one 60 mm 0.71 pt line printed ~80 times = 4.97 m)"""
    H = collections.Counter(); seen = set()
    for g in pymupdf.open(pdf)[0].get_drawings():
        if g.get('type') not in ('s', 'fs') or not g.get('width'): continue
        w = round(g['width'], 2); on = 1.0
        d = g.get('dashes')
        if d and '[' in d:
            v = [float(x) for x in re.findall(r'[\d.]+', d.split(']')[0])]
            if v and sum(v) > 0: on = sum(v[0::2]) / sum(v)
        for it in g['items']:
            pts = [it[1], it[-1]] if it[0] in 'lc' else ([it[1].tl, it[1].tr, it[1].br, it[1].bl, it[1].tl] if it[0] == 're' else [])
            for a, b in zip(pts, pts[1:]):
                cx, cy = (a.x + b.x) / 2 * MM, (a.y + b.y) / 2 * MM
                if box and not (box[0] <= cx <= box[2] and box[1] <= cy <= box[3]): continue
                if dedup:
                    k = (w,) + tuple(sorted(((round(a.x, 2), round(a.y, 2)), (round(b.x, 2), round(b.y, 2)))))
                    if k in seen: continue
                    seen.add(k)
                H[w] += math.hypot(b.x - a.x, b.y - a.y) * MM * on
    return H


def main(argv):
    ap = argparse.ArgumentParser(); ap.add_argument('revit'); ap.add_argument('ours'); ap.add_argument('--box', type=float, nargs=4); ap.add_argument('--no-dedup', action='store_true')
    ap.add_argument('--view'); ap.add_argument('--svg'); a = ap.parse_args(argv)
    box = a.box
    if a.view and a.svg:
        s = open(a.svg, encoding='utf-8').read()
        m = re.search(r'<g data-view="%s"[^>]*clip-path="url\(#(\w+)\)"' % a.view, s)
        r = re.search(r'<clipPath id="%s"><rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"' % m.group(1), s) if m else None
        if r: x, y, w, h = map(float, r.groups()); box = [x, y, x + w, y + h]
    print('box', box)
    R, O = hist(a.revit, box, not a.no_dedup), hist(a.ours, box, not a.no_dedup)
    print('width_pt  revit_mm  ours_mm')
    for w in sorted(set(R) | set(O)):
        if R[w] + O[w] >= 5: print('%7.2f %9.0f %8.0f' % (w, R[w], O[w]))
    print('total %9.0f %8.0f' % (sum(R.values()), sum(O.values())))


if __name__ == '__main__':
    main(sys.argv[1:])
