"""dash_phase.py PDF [min_len_pt]: collinear axis-aligned dash runs (same stroke width, gaps < 40 pt) -> first / last dash length.
Revit centres a line pattern on its line (equal end dashes); a pattern anchored at one end shows unequal ends."""
import sys, collections, pymupdf
p = pymupdf.open(sys.argv[1])[0]; ml = float(sys.argv[2]) if len(sys.argv) > 2 else 200
runs = collections.defaultdict(list)
for d in p.get_drawings():
    w = round(d.get('width') or 0, 2)
    for it in d['items']:
        if it[0] != 'l': continue
        a, b = it[1], it[2]
        if abs(a.x - b.x) < 0.02: runs[('v', round(a.x, 1), w)].append((min(a.y, b.y), max(a.y, b.y)))
        elif abs(a.y - b.y) < 0.02: runs[('h', round(a.y, 1), w)].append((min(a.x, b.x), max(a.x, b.x)))
n = eq = 0
for k, s in sorted(runs.items()):
    s = sorted(set((round(u, 2), round(v, 2)) for u, v in s))
    # split into runs at gaps > 40 pt
    groups = [[s[0]]]
    for u, v in s[1:]:
        if u - groups[-1][-1][1] > 40: groups.append([])
        groups[-1].append((u, v))
    for g in groups:
        if len(g) < 4 or g[-1][1] - g[0][0] < ml: continue
        a = g[0][1] - g[0][0]; b = g[-1][1] - g[-1][0]; n += 1; eq += abs(a - b) < 0.6
        print(k, 'span %.1f..%.1f' % (g[0][0], g[-1][1]), 'n', len(g), 'first %.2f last %.2f' % (a, b), 'EQUAL' if abs(a - b) < 0.6 else '')
print('runs', n, 'equal ends', eq)
