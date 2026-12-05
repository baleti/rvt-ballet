"""words_diff.py ORACLE_DIR OURS_DIR [--cache DIR] [--only P101,S600] [--list] [--json OUT.jsonl]
Per sheet, every Revit PDF word the dashboard metric misses (tools/pdf_strict.py: same text, centres within 2.8 pt, visible words only),
with Revit x y, the nearest word of ours, offset dx dy (pt, ours - Revit) and a class:
  hidden      Revit word with no ink under it (text a viewport / crop clips away; the metric already leaves it out, counted apart)
  shifted     same text in ours 2.8 .. 40 pt away (unmatched, or else matched to another Revit word) (sub: dx / dy / both; 'width' when the word widths differ > 4 pct)
  width       same text within 2.8 pt in y but the box width differs > 4 pct and the centre is off by > 2.8 pt in x (font / size / kerning)
  split       Revit word = several words of ours side by side (or a prefix / part of one), i.e. runs split or merged differently
  wrong       a different word of ours sits on the Revit word (centre within 2.8 pt): wrong text (number format, value, case)
  ours_hidden same text near, but ours has no ink there (we write it but clip it away)
  far         same text exists in ours only > 40 pt away
  absent      nothing of ours there
Region of each miss (from ORACLE_DIR/sheets.json): viewport view type and name, schedule, or sheet (title block / sheet annotations).
Element id of our nearest word (SVG data-e) where our sheet SVG is found in the render cache (--cache, default RVT_SHEETS_CACHE).
Aggregates: misses by class, by region, by class x region, over all sheets; then hit totals (words_hit / words_revit, as the dashboard)."""
import sys, os, json, glob, re, collections
import pymupdf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pdf_strict
TOL = 2.8; NEAR = 40.0


def words_full(p):
    """(text, cx, cy, w, h, x0, y0, x1, y1, block, line) per word"""
    out = []
    for w in p.get_text('words'):
        out.append((w[4], (w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w[2] - w[0], w[3] - w[1], w[0], w[1], w[2], w[3], w[5], w[6]))
    return out


def ink(M, x, y):
    k = pdf_strict.DPI / 72.0
    x0 = int(max(0, (x - 2) * k)); x1 = int((x + 2) * k) + 1; y0 = int(max(0, (y - 2) * k)); y1 = int((y + 2) * k) + 1
    return bool(M[y0:y1, x0:x1].any())


def regions(sheet):
    """[(name, x0, y0, x1, y1)] in page pt; title block frame gives the page origin"""
    tb = (sheet.get('titleblocks') or [None])[0]
    if tb: X0, Y1 = tb['min'][0], tb['max'][1]
    else: X0, Y1 = sheet['outline'][0], sheet['outline'][3]
    def pt(a, b): return ((a[0] - X0) * 864, (Y1 - b[1]) * 864, (b[0] - X0) * 864, (Y1 - a[1]) * 864)
    out = []
    for s in sheet.get('schedules') or []: out.append(('schedule',) + pt(s['min'], s['max']))
    for v in sheet.get('viewports') or []: out.append(('vp:%s' % v.get('vtype'),) + pt(v['min'], v['max']))
    return out


def region_of(R, x, y):
    best = None
    for n, x0, y0, x1, y1 in R:
        if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
            a = (x1 - x0) * (y1 - y0)
            if best is None or a < best[0]: best = (a, n)
    return best[1] if best else 'sheet'




def svg_ids(cache, src, sid):
    """[(x pt, y pt, element id)] of our sheet SVG text anchors (mm -> pt)"""
    if not cache or not src: return []
    for m in glob.glob(os.path.join(cache, '*', 'meta.json')):
        try:
            if json.load(open(m)).get('path') != src: continue
        except Exception: continue
        f = os.path.join(os.path.dirname(m), 'sheet_%d.svg' % sid)
        if not os.path.exists(f): continue
        k = 72 / 25.4; out = []
        for t in re.finditer(r'<text[^>]*>', open(f, errors='replace').read()):
            g = re.search(r'translate\(([-\d.]+)[ ,]([-\d.]+)\)', t.group(0)); e = re.search(r'data-e="(\d+)"', t.group(0))
            if g: out.append((float(g.group(1)) * k, float(g.group(2)) * k, int(e.group(1)) if e else 0))
        return out
    return []


def nearest_id(ids, x, y):
    if not ids: return 0
    d, e = min(((ax - x) ** 2 + (ay - y) ** 2, e) for ax, ay, e in ids)
    return e if d < 60 ** 2 else 0


def classify(r, wo, used, A):
    t, x, y, w, h = r[:5]
    near = [o for i, o in enumerate(wo) if i not in used]
    same = [o for o in near if o[0] == t]
    if same:
        o = min(same, key=lambda o: abs(o[1] - x) + abs(o[2] - y)); dx, dy = o[1] - x, o[2] - y
        dw = (o[3] - w) / max(w, .1)
        if abs(dx) < NEAR and abs(dy) < NEAR:
            if not ink(A, o[1], o[2]): c = 'ours_hidden'
            elif abs(dy) < TOL and abs(dw) > .04: c = 'width'
            else: c = 'shifted'
            return c, o, dx, dy, dw
    # same text near but already matched to another Revit word (repeated labels, e.g. a schedule title per segment): still a shift
    taken = [o for i, o in enumerate(wo) if i in used and o[0] == t and abs(o[1] - x) < NEAR and abs(o[2] - y) < NEAR]
    if taken:
        o = min(taken, key=lambda o: abs(o[1] - x) + abs(o[2] - y)); return 'shifted', o, o[1] - x, o[2] - y, (o[3] - w) / max(w, .1)
    # a different word of ours on top
    on = [o for o in near if abs(o[1] - x) < TOL and abs(o[2] - y) < TOL]
    if on:
        o = min(on, key=lambda o: abs(o[1] - x) + abs(o[2] - y))
        if (t in o[0] or o[0] in t) and len(o[0]) != len(t): return 'split', o, o[1] - x, o[2] - y, 0
        return 'wrong', o, o[1] - x, o[2] - y, 0
    # split / merge: ours words overlapping the Revit box that are parts of it, or one ours word containing it
    ov = [o for o in near if o[5] < r[7] and o[7] > r[5] and o[6] < r[8] and o[8] > r[6]]
    if ov and (any(o[0] in t for o in ov) or any(t in o[0] for o in ov)):
        o = max(ov, key=lambda o: min(o[7], r[7]) - max(o[5], r[5])); return 'split', o, o[1] - x, o[2] - y, 0
    if ov:
        o = ov[0]; return 'wrong', o, o[1] - x, o[2] - y, 0
    if same:
        o = min(same, key=lambda o: abs(o[1] - x) + abs(o[2] - y)); return 'far', o, o[1] - x, o[2] - y, 0
    if near:
        o = min(near, key=lambda o: abs(o[1] - x) + abs(o[2] - y)); return 'absent', o, o[1] - x, o[2] - y, 0
    return 'absent', None, 0, 0, 0


def sheet_diff(ours_pdf, revit_pdf, sheet, cache=None, src=None):
    a = pymupdf.open(ours_pdf)[0]; b = pymupdf.open(revit_pdf)[0]
    A = pdf_strict.mask(a); B = pdf_strict.mask(b)
    wo_all = words_full(a); wr_all = words_full(b)
    wo_i = [i for i, o in enumerate(wo_all) if ink(A, o[1], o[2])]; wo = [wo_all[i] for i in wo_i]; wr = [r for r in wr_all if ink(B, r[1], r[2])]
    hidden = [r for r in wr_all if not ink(B, r[1], r[2])]
    used = set(); miss = []                       # used: indices into wo_all (classify looks at wo_all, so an ours word without ink reads 'ours_hidden')
    for r in wr:                                  # same greedy order as pdf_strict.meas, so hit counts equal the dashboard's
        for i in wo_i:
            o = wo_all[i]
            if i not in used and o[0] == r[0] and abs(r[1] - o[1]) < TOL and abs(r[2] - o[2]) < TOL: used.add(i); break
        else: miss.append(r)
    R = regions(sheet) if sheet else []; ids = svg_ids(cache, src, sheet['id']) if sheet else []
    rows = []
    for r in miss:
        c, o, dx, dy, dw = classify(r, wo_all, used, A)
        rows.append(dict(t=r[0], x=round(r[1], 1), y=round(r[2], 1), h=round(r[4], 1), cls=c, ours=o[0] if o else None,
                         dx=round(dx, 1), dy=round(dy, 1), dw=round(dw, 3), region=region_of(R, r[1], r[2]),
                         e=nearest_id(ids, o[1], o[2]) if o else 0))
    return dict(hit=len(wr) - len(miss), revit=len(wr), ours=len(wo), hidden=len(hidden),
                hidden_words=[(h[0], round(h[1]), round(h[2])) for h in hidden], miss=rows)


def main(argv):
    od, ours = argv[1], argv[2]
    cache = argv[argv.index('--cache') + 1] if '--cache' in argv else os.environ.get('RVT_SHEETS_CACHE')
    only = set(argv[argv.index('--only') + 1].split(',')) if '--only' in argv else None
    out = open(argv[argv.index('--json') + 1], 'a') if '--json' in argv else None
    src = argv[argv.index('--src') + 1] if '--src' in argv else None
    meta = json.load(open(os.path.join(od, 'sheets.json')))
    tot = collections.Counter(); by = collections.Counter(); byr = collections.Counter(); cr = collections.Counter()
    for s in meta['sheets']:
        if only and s['number'] not in only: continue
        rp = os.path.join(od, 'S%d.pdf' % s['id']); op = os.path.join(ours, 'S%d.pdf' % s['id'])
        if not (os.path.exists(rp) and os.path.exists(op)): continue
        d = sheet_diff(op, rp, s, cache, src)
        tot['hit'] += d['hit']; tot['revit'] += d['revit']; tot['hidden'] += d['hidden']
        for m in d['miss']: by[m['cls']] += 1; byr[m['region']] += 1; cr[(m['cls'], m['region'])] += 1
        print('%s %-6s hit %d / %d (ours %d, hidden %d) miss %s' % (os.path.basename(od), s['number'], d['hit'], d['revit'], d['ours'], d['hidden'],
              dict(collections.Counter(m['cls'] for m in d['miss']).most_common())))
        if '--list' in argv:
            for m in d['miss']:
                print('   %-11s %-18r @%7.1f %7.1f h%4.1f  ours %-18r d(%6.1f %6.1f) dw %+.3f %s e%d' % (m['cls'], m['t'], m['x'], m['y'], m['h'], m['ours'], m['dx'], m['dy'], m['dw'], m['region'], m['e']))
        if out:
            out.write(json.dumps(dict(oracle=os.path.basename(od), sheet=s['number'], sid=s['id'], **d)) + '\n')
    print('TOTAL', os.path.basename(od), 'words_hit %d / words_revit %d, hidden %d; miss by class %s' % (tot['hit'], tot['revit'], tot['hidden'], dict(by.most_common())))
    print('  by region', dict(byr.most_common())); print('  class x region', dict(cr.most_common(15)))


if __name__ == '__main__': main(sys.argv)
