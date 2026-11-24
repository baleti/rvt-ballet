"""word_miss.py OURS.pdf REVIT.pdf [--all]: Revit words with no same-text word of ours within 2.8 pt, with the nearest same-text match (dx dy, pt),
grouped by (rounded dx, dy) so a constant offset / scale pattern stands out; then our extra words."""
import sys, collections, pymupdf
def W(p): return [(w[4], (w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for w in p.get_text('words')]
o = W(pymupdf.open(sys.argv[1])[0]); r = W(pymupdf.open(sys.argv[2])[0]); used = set(); miss = []
for t, x, y in r:
    for i, (t2, x2, y2) in enumerate(o):
        if i not in used and t2 == t and abs(x - x2) < 2.8 and abs(y - y2) < 2.8: used.add(i); break
    else:
        c = [(abs(x - x2) + abs(y - y2), round(x2 - x, 1), round(y2 - y, 1)) for t2, x2, y2 in o if t2 == t]
        miss.append((t, round(x), round(y), min(c)[1:] if c else None))
g = collections.Counter((round(m[3][0]), round(m[3][1])) if m[3] else None for m in miss)
print('missed', len(miss), 'of', len(r), '| offset groups (dx,dy):', g.most_common(12))
if '--all' in sys.argv:
    for m in miss: print(m)
ex = [o[i] for i in range(len(o)) if i not in used]; print('extra ours', len(ex), [e[0] for e in ex[:40]])
