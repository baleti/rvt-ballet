"""pdf_spans.py A.pdf [B.pdf] X0 Y0 X1 Y1: text spans (font, size, origin, bbox, text) of each PDF inside a page box (pt), for word-level diffs"""
import sys, pymupdf
args = sys.argv[1:]; box = [float(v) for v in args[-4:]]; files = args[:-4]
for f in files:
    print('==', f)
    for b in pymupdf.open(f)[0].get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                x0, y0, x1, y1 = s['bbox']
                if x1 < box[0] or x0 > box[2] or y1 < box[1] or y0 > box[3]: continue
                t = ''.join(c['c'] for c in s['chars'])
                print('  %-22s %5.2f o(%7.1f %7.1f) bb(%7.1f %7.1f %7.1f %7.1f) dir(%.2f %.2f) %r' % (s['font'][:22], s['size'], s['origin'][0], s['origin'][1], x0, y0, x1, y1, l['dir'][0], l['dir'][1], t))
