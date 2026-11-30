"""PDF export of sheets: the cached sheet SVGs (paper size in mm) -> one PDF page each through rsvg-convert (cairo, vector).
CLI:  rvt-sheets pdf FILE.rvt OUT.pdf [SHEET_NUMBER...]   (all sheets by default, in sheet-number order; missing drawings are rendered)
The server serves GET /api/{mid}/sheet/{id}.pdf and /api/{mid}/sheets.pdf from the same function."""
import math, os, sys, re, html, shutil, subprocess, tempfile

_TEXT_SCALED = re.compile(r'<text\b([^>]*?)transform="([^"]*?)scale\(([\d.]+) 1\)"([^>]*)>(.*?)</text>', re.S)
_FONT = {}


def _font(bold=False):
    if bold not in _FONT:
        from fontTools.ttLib import TTFont
        f = ''
        if shutil.which('fc-match'): f = subprocess.run(['fc-match', '-f', '%{file}', 'Arial:bold' if bold else 'Arial'], capture_output=True, text=True).stdout.strip()
        if not f:
            from . import _plat; r = _plat.fonts().find('Arial', bold=bold); f = (r[0] if isinstance(r, (tuple, list)) else r) or ''
        _FONT[bold] = TTFont(f)
    return _FONT[bold]


def _text_path(txt, size, anchor, bold):
    """SVG path data (y down, origin at the baseline start) of a string in Arial at the given size"""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    f = _font(bold); gs = f.getGlyphSet(); cmap = f.getBestCmap(); hmtx = f['hmtx']; k = size / f['head'].unitsPerEm
    names = [cmap.get(ord(c), '.notdef') for c in txt]; w = sum(hmtx[n][0] for n in names) * k
    x = -w / 2 if anchor == 'middle' else -w if anchor == 'end' else 0.0
    pen = SVGPathPen(gs)
    for n in names:
        gs[n].draw(TransformPen(pen, (k, 0, 0, -k, x, 0))); x += hmtx[n][0] * k
    return pen.getCommands()


_PAPERS = [(1189, 841), (841, 594), (594, 420), (420, 297), (297, 210)]   # ISO A0..A4 (mm); Revit prints on the paper size, not on the title block extents


def snap_paper(svg, tol=2.5):
    """sheet SVG within `tol` mm of an ISO paper size (either orientation) -> same SVG on the exact paper (viewBox widened, content untouched).
    OFF by default (RVT_PAPER_SNAP=1 restores it): Revit's own PDF export (2022+ PDFExportOptions) uses the sheet size, e.g. 2022 rme_basic M701
    page 3367.4 x 2381.0 pt = the 1188 x 840 mm title block, not A0 (3371.0 x 2383.9); the ISO snap matched 2020 PRINTS, not exports."""
    if os.environ.get('RVT_PAPER_SNAP', '0') != '1': return svg
    m = re.match(r'<svg ([^>]*?)width="([\d.]+)mm" height="([\d.]+)mm" viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    if not m: return svg
    w, h = float(m.group(2)), float(m.group(3))
    for a, b in _PAPERS:
        for pw, ph in ((a, b), (b, a)):
            if abs(w - pw) <= tol and abs(h - ph) <= tol and (w, h) != (pw, ph):
                return svg[:m.start(2)] + '%.2fmm" height="%.2fmm" viewBox="0 0 %.3f %.3f"' % (pw, ph, pw, ph) + svg[m.end():]
    return svg


def revit_page(svg):
    """Revit 2022+ PDF export page = the sheet size in 1/600 inch device units, FLOORED, with the sheet centred on it (MediaBox is centred on 0):
    2022/23 rst A1 840 x 594 mm = 19842.52 x 14031.50 units -> [-1190.52 -841.86 1190.52 841.86] pt; rme A0 1188 x 840 mm 28062.99 x 19842.52 ->
    3367.44 x 2381.04 pt. EMPIRICAL exception: a 42 in wide sheet (25200 units exactly; Snowdon 2024-26 x 7 sets, 2022/23 rst_advanced 42 x 30)
    prints 25202 units wide, MediaBox [-1512.12 -1080 1512.12 1080] (3024.24 x 2160 pt; the 30 in height stays 18000); no file field explains it.
    Our page was the title block itself, so the right border line sat half off the page (Snowdon P106: P .908 -> .916 from that column alone).
    RVT_REVIT_PAGE=0 off."""
    if os.environ.get('RVT_REVIT_PAGE', '1') != '1': return svg
    m = re.match(r'<svg ([^>]*?)width="([\d.]+)mm" height="([\d.]+)mm" viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg)
    if not m: return svg
    w, h, vx, vy, vw, vh = (float(m.group(i)) for i in range(2, 8))
    if abs(vw - w) > 1e-3 or abs(vh - h) > 1e-3: return svg                # viewBox not in paper mm: leave alone
    U = 600 / 25.4                                                          # device units per mm
    def page(mm, wide):
        u = mm * U
        if wide and abs(u - 25200) < 0.05: return 25202
        return math.floor(u + 1e-6)
    pw, ph = page(w, True) / U, page(h, False) / U
    # only a page LARGER than the sheet is applied (the 42 in case): shrinking an A1 / A0 page by 0.03 pt per side cut our title block's top
    # border row off at 150 dpi (2022 rst_basic S001 R .955 -> .952), where the unshrunk page already matched Revit's edge rows
    pw, ph = max(pw, w), max(ph, h)
    if abs(pw - w) < 1e-6 and abs(ph - h) < 1e-6: return svg
    nx, ny = vx - (pw - w) / 2, vy - (ph - h) / 2
    return svg[:m.start(2)] + '%.4fmm" height="%.4fmm" viewBox="%.4f %.4f %.4f %.4f"' % (pw, ph, nx, ny, pw, ph) + svg[m.end():]


def exact_page(pdf, svg):
    """Chromium prints the page in whole points (3024.24 pt -> 3024): set the MediaBox of the one-page `pdf` to the SVG's exact mm size,
    top-left corner fixed (the content keeps its place). Needs pymupdf; without it the page stays rounded."""
    m = re.match(r'<svg [^>]*?width="([\d.]+)mm" height="([\d.]+)mm"', svg)
    if not m: return
    W, H = float(m.group(1)) * 72 / 25.4, float(m.group(2)) * 72 / 25.4
    try: import pymupdf
    except ImportError: return
    d = pymupdf.open(pdf); pg = d[0]; mb = pg.mediabox
    if abs(mb.width - W) < 0.005 and abs(mb.height - H) < 0.005: d.close(); return
    pg.set_mediabox(pymupdf.Rect(mb.x0, mb.y1 - H, mb.x0 + W, mb.y1))
    tmp = pdf + '.mb'; d.save(tmp); d.close(); os.replace(tmp, pdf)


def flatten_scaled_text(svg):
    """cairo's PDF backend squeezes text carrying a non-uniform scale (width factor: the glyph advances are not scaled): such strings become glyph outlines"""
    def rep(m):
        pre, tr, sx, post, body = m.groups()
        if abs(float(sx) - 1) < 0.3: return m.group(0)                 # mild width factors (0.85) survive cairo's squeeze visibly unharmed; outlines look heavier at small sizes
        attrs = pre + post
        try:
            size = float(re.search(r'font-size="([\d.]+)"', attrs).group(1)); fill = (re.search(r'fill="([^"]*)"', attrs) or [None, '#000'])[1]
            anchor = (re.search(r'text-anchor="(\w+)"', attrs) or [None, 'start'])[1]; bold = 'font-weight="bold"' in attrs or 'font-weight="700"' in attrs
            tsp = re.findall(r'<tspan([^>]*)>(.*?)</tspan>', body, re.S)
            if not tsp: tsp = [('', body)]
            d = []; y = 0.0
            for a, t in tsp:
                dy = re.search(r'dy="([-\d.]+)"', a); y += float(dy.group(1)) if dy else 0.0
                x = re.search(r'\bx="([-\d.]+)"', a); x = float(x.group(1)) if x else 0.0
                t = html.unescape(re.sub(r'<[^>]+>', '', t))
                if t.strip(): d.append('<path transform="translate(%g %g)" d="%s"/>' % (x, y, _text_path(t, size, anchor, bold)))
            return '<g transform="%sscale(%s 1)" fill="%s">%s</g>' % (tr, sx, fill, ''.join(d))
        except Exception: return m.group(0)
    return _TEXT_SCALED.sub(rep, svg)


def _svgs_to_pdf_browser(svg_files, out_pdf):
    """no rsvg-convert (Windows / macOS): one vector PDF per sheet through headless Edge/Chrome, merged with pypdf when there are several"""
    from . import _plat
    R = _plat.render()
    if not R.browser.find(): raise RuntimeError('rsvg-convert not installed and no Chromium-family browser found (set RVT_BROWSER)')
    tdir = tempfile.mkdtemp(prefix='svgpdf'); parts = []
    try:
        for i, f in enumerate(svg_files):
            t = open(f, encoding='utf-8').read(); g = revit_page(snap_paper(flatten_scaled_text(t)))
            if g != t: f = os.path.join(tdir, '%d.svg' % i); open(f, 'w', encoding='utf-8').write(g)
            parts.append(R.svg_to_pdf(f, os.path.join(tdir, '%d.pdf' % i)))
            if g != t and os.environ.get('RVT_REVIT_PAGE', '1') == '1': exact_page(parts[-1], g)
        if len(parts) == 1: data = open(parts[0], 'rb').read()
        else:
            try: from pypdf import PdfWriter, PdfReader
            except ImportError: raise RuntimeError('several sheets without rsvg-convert need pypdf (pip install pypdf)')
            w = PdfWriter()
            for q in parts:
                for pg in PdfReader(q).pages: w.add_page(pg)
            import io; b = io.BytesIO(); w.write(b); data = b.getvalue()
        _plat.fsio().atomic_write(out_pdf, data)
    finally: shutil.rmtree(tdir, ignore_errors=True)
    return out_pdf


def svgs_to_pdf(svg_files, out_pdf):
    """several SVG files -> one multi-page PDF (each page at the SVG's own width/height)"""
    if not shutil.which('rsvg-convert'): return _svgs_to_pdf_browser(svg_files, out_pdf)
    tmp = out_pdf + '.%d.tmp' % os.getpid()
    tdir = tempfile.mkdtemp(prefix='svgpdf'); files = []
    try:
        for i, f in enumerate(svg_files):
            t = open(f, encoding='utf-8').read(); g = revit_page(snap_paper(flatten_scaled_text(t)))
            if g != t: f = os.path.join(tdir, '%d.svg' % i); open(f, 'w', encoding='utf-8').write(g)
            files.append(f)
        subprocess.run(['rsvg-convert', '-f', 'pdf', '-o', tmp] + files, check=True, capture_output=True, timeout=600)
    finally: shutil.rmtree(tdir, ignore_errors=True)
    os.replace(tmp, out_pdf)
    return out_pdf


def model_pdf(m, sheet_ids, out_pdf):
    """m: drawings.Model; renders sheets that are not cached yet, then writes the PDF; returns out_pdf"""
    files = []
    for sid in sheet_ids:
        m.svg('sheet', sid)                                  # cached or rendered now
        files.append(m.cache.fn('sheet_%d.svg' % sid))
    return svgs_to_pdf(files, out_pdf)


def main():
    import argparse
    ap = argparse.ArgumentParser(prog='rvt-sheets pdf'); ap.add_argument('file'); ap.add_argument('out'); ap.add_argument('sheets', nargs='*')
    a = ap.parse_args()
    from .drawings import Model
    m = Model(os.path.abspath(a.file), allow_stale=True)
    if m._summary is None:
        m.decoder(); m._summary = m._make_summary()
    ids = [s['id'] for s in m._summary['sheets'] if not a.sheets or str(s['number']) in a.sheets]
    if not ids: sys.exit('no sheets' + (' matching %s' % a.sheets if a.sheets else ' in this file'))
    model_pdf(m, ids, os.path.abspath(a.out))
    print('wrote %s (%d sheet%s)' % (a.out, len(ids), 's' if len(ids) > 1 else ''))


if __name__ == '__main__': main()
