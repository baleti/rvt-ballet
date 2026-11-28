"""shade_attrib.py SRC.rvt REVIT.pdf OURS.pdf OURS_ID.pdf [--box X0,Y0,X1,Y1] [--top N] [--json]
Numeric attribution of shaded / filled 3D image differences per ELEMENT (no images to look at).
OURS_ID.pdf is the same sheet rendered with RVT_SHADE_DEBUG=id (every shaded triangle painted with its element id as a 24-bit colour, unlit, opaque);
it registers exactly with OURS.pdf. Pages are rasterised at 150 dpi (the judge's resolution). For each element id visible in the id page
(inside --box, page pt, default whole page): pixel count, our mean colour, Revit's mean colour at the same pixels, mean grey difference
(ours - Revit) and ink counts as tools/pdf_strict.py (grey < 200): extra = ours ink / Revit not, missing = Revit ink / ours not.
Rows also carry category, class and the element's type / material names when the decoder knows them. Sorted by |extra| + |missing|.
Edge pixels of the id image (blended between ids) are dropped: only ids that occur in the decoded element set count."""
import sys, os, json, collections
import numpy as np
import pymupdf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DPI = 150


def raster(p):
    pm = pymupdf.open(p)[0].get_pixmap(dpi=DPI, colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, 3)


def main(argv):
    src, ref, ours, oid = argv[:4]
    top = int(argv[argv.index('--top') + 1]) if '--top' in argv else 25
    R = raster(ref).astype(float); O = raster(ours).astype(float); I = raster(oid).astype(np.int64)
    h = min(R.shape[0], O.shape[0], I.shape[0]); w = min(R.shape[1], O.shape[1], I.shape[1])
    R, O, I = R[:h, :w], O[:h, :w], I[:h, :w]
    if '--box' in argv:
        x0, y0, x1, y1 = [float(v) * DPI / 72 for v in argv[argv.index('--box') + 1].split(',')]
        m = np.zeros((h, w), bool); m[int(y0):int(y1), int(x0):int(x1)] = True
    else: m = np.ones((h, w), bool)
    ids = (I[..., 0] << 16) | (I[..., 1] << 8) | I[..., 2]
    from rvtsheets.decode import Decoder
    dec = Decoder(src); doc = dec.doc(); f = dec.f
    from rvtsheets.viewdraw import ViewDrawer
    info = ViewDrawer(dec, doc).vis.info.info
    rg = R.mean(2); og = O.mean(2)
    ink_r = rg < 200; ink_o = og < 200
    valid = m & np.isin(ids, np.fromiter(info.keys(), np.int64))
    out = []
    sel = valid.ravel(); idv = ids.ravel()[sel]
    uq, inv = np.unique(idv, return_inverse=True)
    cnt = np.bincount(inv)
    def S(a): return np.bincount(inv, weights=a.ravel()[sel], minlength=len(uq))
    Os = [S(O[..., c]) for c in range(3)]; Rs = [S(R[..., c]) for c in range(3)]
    dg = S(og - rg); ex = S((ink_o & ~ink_r).astype(float)); mi = S((ink_r & ~ink_o).astype(float))
    from rvtsheets.reader import ob
    for j, eid in enumerate(uq):
        n = int(cnt[j])
        if n < 20: continue
        e = info.get(int(eid)) or {}
        cat = (doc['categories'].get(e.get('cat')) or {}).get('name')
        tname = None
        try:
            rec = f.rec(int(eid)) or {}
            ii = (rec.get('fields') or {}).get('m_pInstanceInfo') or {}
            sid = f.eid((ob(ii) or {}).get('m_symbolId')) if ii else f.eid((rec.get('fields') or {}).get('m_attrId'))
            tname = (((f.rec(sid) or {}).get('fields') or {}).get('m_symbolInfo') or {}).get('m_name') if sid else None
        except Exception: pass
        out.append({'eid': int(eid), 'cls': e.get('cls'), 'cat': cat, 'type': tname, 'px': n,
                    'ours_rgb': [int(round(Os[c][j] / n)) for c in range(3)], 'revit_rgb': [int(round(Rs[c][j] / n)) for c in range(3)],
                    'dgrey': round(float(dg[j] / n), 1), 'extra': int(ex[j]), 'missing': int(mi[j])})
    out.sort(key=lambda r: -(r['extra'] + r['missing']))
    bycat = collections.defaultdict(lambda: [0, 0, 0, 0.0])
    for r in out:
        b = bycat[r['cat']]; b[0] += r['px']; b[1] += r['extra']; b[2] += r['missing']; b[3] += r['dgrey'] * r['px']
    cats = sorted(({'cat': k, 'px': v[0], 'extra': v[1], 'missing': v[2], 'dgrey': round(v[3] / max(v[0], 1), 1)} for k, v in bycat.items()), key=lambda r: -(r['extra'] + r['missing']))
    if '--json' in argv:
        print(json.dumps({'elements': out, 'categories': cats})); return
    print('id-covered px %d (of box %d); extra %d missing %d' % (int(valid.sum()), int(m.sum()), sum(r['extra'] for r in out), sum(r['missing'] for r in out)))
    print('by category:')
    for r in cats[:top]: print('  %-28s px %8d extra %7d missing %7d dgrey %+6.1f' % (r['cat'], r['px'], r['extra'], r['missing'], r['dgrey']))
    print('by element:')
    for r in out[:top]:
        print('  %8d %-14s %-22s %-28s px %7d ours %-15s revit %-15s dgrey %+6.1f extra %6d missing %6d' % (
            r['eid'], r['cls'], (r['cat'] or '')[:22], (r['type'] or '')[:28], r['px'], r['ours_rgb'], r['revit_rgb'], r['dgrey'], r['extra'], r['missing']))


if __name__ == '__main__':
    main(sys.argv[1:])
