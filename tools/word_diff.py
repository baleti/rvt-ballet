"""word_diff.py REVIT.pdf OURS.pdf [--box X0 Y0 X1 Y1 (mm)] [--top N]
Text-position judge: words of both PDF text layers matched by text (nearest same-text word within 30 mm), per match dx / dy of the centre
(mm, ours - Revit), width ratio (ours / Revit) and height ratio. Summary: median dx / dy / width ratio, share of matches within 0.71 pt,
and the worst matches. Systematic font-width or anchor errors show as a width ratio != 1 or a common dx."""
import sys, argparse, collections
import numpy as np, pymupdf

MM = 25.4 / 72


def words(pdf, box):
    out = []
    for w in pymupdf.open(pdf)[0].get_text('words'):
        x0, y0, x1, y1, t = w[0] * MM, w[1] * MM, w[2] * MM, w[3] * MM, w[4]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if box and not (box[0] <= cx <= box[2] and box[1] <= cy <= box[3]): continue
        out.append((t, cx, cy, x1 - x0, y1 - y0))
    return out


def match(R, O, maxd=30.0):
    by = collections.defaultdict(list)
    for i, o in enumerate(O): by[o[0]].append(i)
    used = set(); pairs = []
    for r in sorted(R, key=lambda r: -len(r[0])):
        best = None
        for i in by.get(r[0], ()):
            if i in used: continue
            d = np.hypot(O[i][1] - r[1], O[i][2] - r[2])
            if d < maxd and (best is None or d < best[0]): best = (d, i)
        if best: used.add(best[1]); pairs.append((r, O[best[1]]))
    return pairs


def main(argv):
    ap = argparse.ArgumentParser(); ap.add_argument('revit'); ap.add_argument('ours'); ap.add_argument('--box', type=float, nargs=4); ap.add_argument('--top', type=int, default=15)
    a = ap.parse_args(argv)
    R, O = words(a.revit, a.box), words(a.ours, a.box); P = match(R, O)
    if not P: print('revit words', len(R), 'ours', len(O), 'matched 0'); return
    dx = np.array([o[1] - r[1] for r, o in P]); dy = np.array([o[2] - r[2] for r, o in P])
    wr = np.array([o[3] / r[3] for r, o in P if r[3] > 0.3]); hr = np.array([o[4] / r[4] for r, o in P if r[4] > 0.3])
    ok = (np.hypot(dx, dy) <= 0.25).mean()
    print('revit words %d ours %d matched %d (%.0f%% within 0.25 mm); median dx %+.2f dy %+.2f mm; width ratio median %.3f (IQR %.3f-%.3f); height ratio %.3f'
          % (len(R), len(O), len(P), 100 * ok, np.median(dx), np.median(dy), np.median(wr) if len(wr) else 0, *(np.percentile(wr, [25, 75]) if len(wr) else (0, 0)), np.median(hr) if len(hr) else 0))
    for (r, o), d in sorted(zip(P, np.hypot(dx, dy)), key=lambda t: -t[1])[:a.top]:
        print('  %-24s revit (%.1f, %.1f) w %.2f h %.2f | dx %+.2f dy %+.2f w x%.3f' % (r[0][:24], r[1], r[2], r[3], r[4], o[1] - r[1], o[2] - r[2], o[3] / r[3] if r[3] else 0))
    um = collections.Counter(r[0] for r in R) - collections.Counter(o[0] for r, o in P)
    print('unmatched revit words (top):', ', '.join('%s x%d' % kv for kv in um.most_common(10)))


if __name__ == '__main__':
    main(sys.argv[1:])
