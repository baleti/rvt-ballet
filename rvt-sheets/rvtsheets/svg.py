"""drawing dict (sheet feet coordinates, y up) -> SVG in paper millimetres (y down)."""
import html, math, os
from .decode import FT_MM, color

def line_pitch(font=None):
    """baseline-to-baseline in em: Arial 1.22, Trebuchet 1.26 (Snowdon cover sheet PDF: 3/32in notes 12 pt over 9.5 pt, titleblock addresses 8.4 mm over 6.7 mm)"""
    import os
    if 'trebuchet' in (font or '').lower() and os.environ.get('RVT_TEXTBASE', '1') == '1': return 1.26
    # Arial without a stored text height: the GDI cell height (win ascent + descent 1.1172 em), not 1.15 (Revit 2022 / 2023 PDFs: viewport
    # titles 24 pt pitch 26.81, 20 pt 22.31, legend notes 6 pt 6.75, wrapped titles 12.5 pt 14.06, rst_basic S001 \fs143 title 79.8 at 71.5;
    # ours 1.15 em: 27.59 / 23.0 / 6.9 / 14.38 / 82.2; RVT_ARIAL_WINPITCH=0: 1.15)
    if (font or '').lower().startswith('arial') and 'black' not in (font or '').lower() and 'narrow' not in (font or '').lower() \
            and 'RVT_LINE_PITCH' not in os.environ and os.environ.get('RVT_ARIAL_WINPITCH', '1') == '1':
        return WIN_EM['arial']
    return LINE_PITCH


LINE_PITCH = float(os.environ.get('RVT_LINE_PITCH', '1.15'))      # baseline-to-baseline distance in em (measured on the 2026 rosetta sheet export)
PDF_MIN_W = float(os.environ.get("RVT_PDF_MIN_W", str(25.4 / 300)))      # mm: Revit PDF export prints nothing thinner than 0.24 pt
SHEET_MIN_W = float(os.environ.get('RVT_SHEET_MIN_W', str(PDF_MIN_W)))      # sheet-level hairlines: Revit's PDF floor 1/300 in (was 0.13 mm, fitted to the 2020/21 150 dpi PNG export where 0.076 mm pens anti-alias to light grey)
EM = 1 / 0.72          # Revit 'Text Size' -> font em size (RTF \fs of 229 notes = 1.388 x type size)
FONT_MAP = {'Arial': "Arial, 'Liberation Sans', Arimo, Helvetica, sans-serif", 'Arial Narrow': "'Arial Narrow', 'Liberation Sans Narrow', 'Nimbus Sans Narrow', sans-serif",
            'Arial Black': "'Arial Black', Arial, 'Liberation Sans', sans-serif",
            'Trebuchet MS': "'Trebuchet MS', 'Noto Sans', 'Open Sans', Arial, sans-serif", 'Verdana': "Verdana, 'DejaVu Sans', sans-serif",
            'Georgia': "Georgia, 'Liberation Serif', Tinos, 'Times New Roman', serif", 'Times New Roman': "'Times New Roman', 'Liberation Serif', Tinos, serif",
            'Courier New': "'Courier New', 'Liberation Mono', Cousine, 'Nimbus Mono PS', 'DejaVu Sans Mono', monospace",      # monospace stack: every face here is 0.60 em per glyph like Courier New (rst_advanced GCS title, Revit 2022 PDF CourierNew BoldItalic)
            'Swis721 Lt BT': "'Swis721 Lt BT', Arial, 'Liberation Sans', sans-serif", 'ARchitxt': "Arial, 'Liberation Sans', sans-serif"}     # explicit fallback stacks (metric-compatible open fonts after the Revit font); proprietary fonts are never shipped


WIN_EM = {'arial': 1.1172, 'trebuchet': 1.1611, 'georgia': 1.1362, 'verdana': 1.2153, 'arial black': 1.4102}     # (usWinAscent + usWinDescent) / unitsPerEm of the Microsoft fonts


def tbx_pitch_ok(lh, size_mm, font):
    """is a line pitch taken from a rich text's stored height plausible: within 12 % of the font's GDI line height?
    Revit PDF exports: 2020 Residential A-1 Arial consultant block prints 14.0 pt at 12.5 pt (= 1.117 win height; stored height gives 13.9,
    the plain 1.15 em gives 14.4); 2024 Snowdon title block Trebuchet consultant blocks print 15.7 pt (1.256 em) where the stored height gives
    18.9 pt (1.51 em, 30 % over Trebuchet's 1.161): the stored height is not a line count there, line_pitch(font) is used instead (all baselines
    within 0.1 pt, Snowdon Structural S600 P/R +.017). RVT_TB_TBXPITCH=1 always trusts the stored height (old rule), 0 never."""
    m = os.environ.get('RVT_TB_TBXPITCH', 'check')
    if m in ('0', '1'): return m == '1'
    f = (font or 'arial').lower()
    win = WIN_EM['arial black'] if 'black' in f else next((v for k, v in WIN_EM.items() if k in f), 1.15)
    return abs(lh / (size_mm * win) - 1) <= 0.12


def revit_pt(size_mm, font=None, exact=False):
    """rendered font size (paper mm) as Revit's PDF export prints it: the em (type size x EM) in points rounded UP to the next 0.5 pt (3/32" 9.375 -> 9.5,
    3/16" 18.75 -> 19.0), exact half points stay (1/8" 12.5, 1/4" 25.0, Arial 3/8" 37.5) except from 45 pt up where they move up by 0.5 (1/2" 50 -> 50.5,
    5/8" 62.5 -> 63.0, 1" 100 -> 100.5): measured on the Snowdon and Commercial PDFs (likely single-precision noise in Revit's conversion)"""
    import math, os
    if os.environ.get('RVT_PTSNAP', '1') != '1' or not size_mm: return size_mm
    pt = size_mm / (25.4 / 72)
    x2 = pt * 2
    up_ = 45
    if font and 'trebuchet' in str(font).lower() and os.environ.get('RVT_PTSNAP_TREB30', '1') == '1': up_ = 30      # Trebuchet MS 3/8" (37.5) prints 38.0 (Snowdon 2024-26 title blocks, 423 of 423 words); Arial 3/8" stays 37.5 (rst / rme 2022-23)
    if abs(x2 - round(x2)) < 2e-3: q = round(x2) / 2 + (0.5 if pt >= up_ and not exact else 0.0)
    else: q = math.ceil(x2) / 2
    return q * 25.4 / 72


# baseline of the first text line relative to the anchor, in em, as Revit's PDF export places it (Snowdon sheet / view PDFs vs the SVG anchor, per vertical alignment):
# top: baseline 0.98 em below the anchor, middle: 0.337 em ((ascent - descent) / 2), bottom: the descent above the anchor (Arial 0.225, Trebuchet 0.247)
BASE_OFF = {'trebuchet': (0.95, 0.335, 0.222), 'arial': (0.90, 0.338, 0.225)}      # absolute registration (sheet pages coincide): view titles Arial bottom 0.225, grid bubble digits middle 0.338, titleblock labels top 0.98


def box_slack(p, em, font=None):
    """half the free height (mm) of a label's text box over the font's natural line box (1.17 em Trebuchet, 1.15 em Arial): Revit centres the text in that slack for top and bottom aligned labels (Snowdon sheet S101 PDF: 'Parking' top +0.66 mm, 'Snowdon Towers' bottom -0.70 mm with box 1.77 x size; S000 boxes 1.625 x size sit at 0.0)"""
    import os
    from .decode import FT_MM
    if os.environ.get('RVT_TEXTBASE', '1') != '1' or os.environ.get('RVT_BOXSLACK', '1') != '1' or not p.get('box') or not p.get('label'): return 0.0
    nat = 1.17 if 'trebuchet' in (font or '').lower() else 1.15
    return (p['box'][1] * FT_MM - nat * em) / 2


def first_baseline(valign, n, lh, em, font=None, slack=0.0):
    """dy of the first line (mm) for an anchored text block: valign 0 top, 1 middle, 2 bottom"""
    import os
    if os.environ.get('RVT_TEXTBASE', '1') != '1':
        asc = em * 0.9
        return {0: asc, 1: asc - ((n - 1) * lh + asc) / 2, 2: -(n - 1) * lh}.get(valign or 0, asc)
    top, mid, bot = BASE_OFF['trebuchet' if 'trebuchet' in (font or '').lower() else 'arial']
    if (valign or 0) == 1: return mid * em - (n - 1) * lh / 2
    if valign == 2: return -(n - 1) * lh - bot * em - slack
    return top * em + slack


def rtf_first(em, font=None):
    """first baseline (mm) below the top of a saved-graphics rich-text box: Arial 0.90 em (Commercial cover sheet PDF), Trebuchet 0.99 em (Snowdon)"""
    import os
    if os.environ.get('RVT_TEXTBASE', '1') != '1': return em
    return em * (0.99 if 'trebuchet' in (font or '').lower() else 0.90)


def _wrap_para(para, width, em, name, bold):
    from .viewdraw import wrap_text
    return wrap_text(para, width, em, name, bold).split('\n')


def _run_spans(chars):
    """(char, bold, italic) list -> tspans of equal style"""
    g = []
    for ch, b_, i_ in chars:
        if g and g[-1][1] == b_ and g[-1][2] == i_: g[-1][0] += ch
        else: g.append([ch, b_, i_])
    return ''.join('<tspan%s%s>%s</tspan>' % (' font-weight="bold"' if b_ else '', ' font-style="italic"' if i_ else '', html.escape(t_)) for t_, b_, i_ in g)


def _walk_runs(paras, runs, lines):
    """bold / italic runs per wrapped line: each line must be the next slice of its paragraph (wrapping only drops the spaces at a break); None if not"""
    out = []; pi = 0; pos = 0
    st = [[(b_, i_) for t_, b_, i_ in rl for _ in t_] for rl in runs]
    for ln in lines:
        while pi < len(paras) and pos >= len(paras[pi]) and (ln or pos > len(paras[pi])): pi += 1; pos = 0
        if pi >= len(paras): return None
        para = paras[pi]
        if para[pos:pos + len(ln)] != ln: return None
        seg = []
        for jj, ch in enumerate(ln):
            sv = st[pi][pos + jj]
            if seg and seg[-1][1:] == list(sv): seg[-1][0] += ch
            else: seg.append([ch, sv[0], sv[1]])
        out.append([tuple(x) for x in seg]); pos += len(ln)
        while pos < len(para) and para[pos] == ' ': pos += 1
        if pos >= len(para): pi += 1; pos = 0
    return out if pi >= len(paras) else None


def tspans(lines, dx, first, lh, runs=None, measure=None, tab_mm=12.7, indents=None, lists=None, list_tab=None):
    """one tspan per non-empty line; a blank line only advances the next line by one more pitch (an empty tspan's dy is dropped by SVG renderers)"""
    out = []; pend = 0; dx0 = dx; list_x = None
    for i, l in enumerate(lines):
        if not l.strip() and i > 0 and i < len(lines) - 1 or (not l.strip() and i == 0):
            pend += 1; continue
        dx = dx0 + (indents[i] if indents and i < len(indents) else 0.0)          # rich text paragraph left indent (mm)
        if lists and list_tab and i < len(lists) and lists[i]:
            # list item: number at the indent, its tab advances one full Tab Size, continuation lines line up with the item text
            if '\t' in l and measure:
                num, rest = l.split("\t", 1); item_x = dx + list_tab          # item text one Tab Size after the number start (Snowdon covers, 1/2" and 1/4" types)
                if runs:
                    cs = [(ch, b_, i_) for t_, b_, i_ in runs[i] for ch in t_]
                    k_ = next((q for q, c in enumerate(cs) if c[0] == '\t'), len(cs))
                    inner = '<tspan x="%.3f">%s</tspan><tspan x="%.3f">%s</tspan>' % (dx, _run_spans(cs[:k_]), item_x, _run_spans(cs[k_ + 1:]))
                else:
                    inner = '<tspan x="%.3f">%s</tspan><tspan x="%.3f">%s</tspan>' % (dx, html.escape(num), item_x, html.escape(rest))
                dy = (first if not out else lh) + pend * lh
                out.append('<tspan x="%.3f" dy="%.3f">%s</tspan>' % (dx, dy, inner)); pend = 0; list_x = item_x; continue
            elif list_x is not None and i > 0 and lists[i - 1]:
                dx = list_x
        dy = (first if not out else lh) + (pend * lh if out else pend * lh)
        if runs and '\t' in l and measure and os.environ.get('RVT_TABSTOPS', '1') == '1':      # bold / italic runs and tab stops together
            x = 0.0; parts = []
            for t_, b_, i_ in runs[i]:
                for k, seg in enumerate(t_.split('\t')):
                    if k: x = (int(x / tab_mm + 1e-6) + 1) * tab_mm
                    if seg:
                        parts.append('<tspan x="%.3f"%s%s>%s</tspan>' % (dx + x, ' font-weight="bold"' if b_ else '', ' font-style="italic"' if i_ else '', html.escape(seg))); x += measure(seg) * (1.05 if b_ else 1.0)
            inner = ''.join(parts) or ' '
        elif runs:
            inner = ''.join('<tspan%s%s>%s</tspan>' % (' font-weight="bold"' if b_ else '', ' font-style="italic"' if i_ else '', html.escape(t_)) for t_, b_, i_ in runs[i])
        elif '\t' in l and measure and os.environ.get('RVT_TABSTOPS', '1') == '1':      # rich text tabs: default Riched20 stops every 0.5 in (projectQ build-up key: columns at 36 pt and 108 pt)
            x = 0.0; parts = []
            for k, seg in enumerate(l.split('\t')):
                if k:
                    x = (int(x / tab_mm + 1e-6) + 1) * tab_mm
                if seg:
                    parts.append('<tspan x="%.3f">%s</tspan>' % (dx + x, html.escape(seg))); x += measure(seg)
            inner = ''.join(parts) or ' '
        else: inner = html.escape(l)
        out.append('<tspan x="%.3f" dy="%.3f">%s</tspan>' % (dx, dy, inner)); pend = 0
    return ''.join(out)


def font_stack(name):
    import os
    if name in ('ARchitxt', 'Swis721 Lt BT') and os.environ.get('RVT_ARIAL_NARROW', 'arial') == 'arial': name = 'Arial'      # the Revit reference machines lack these fonts too and print Arial (Snowdon weld-symbol texts: Revit PDF = ArialMT)
    if name == 'Arial Narrow' and os.environ.get('RVT_ARIAL_NARROW', 'arial') == 'arial': name = 'Arial'      # the Revit machines that exported the reference PDFs have no Arial Narrow and print Arial (dimension texts of Snowdon L4: widths equal Arial Bold Italic, not the 18 % narrower Narrow); RVT_ARIAL_NARROW=real keeps the narrow face
    return FONT_MAP.get(name or 'Arial') or ("'%s', Arial, 'Liberation Sans', sans-serif" % name)


def _rgb(c):
    if not c: return '#000'
    return '#%02x%02x%02x' % tuple(int(a) for a in c[:3])


def NOKERN_ATTR():
    """root attribute: Revit's PDF text is not kerned (GDI advance widths). Snowdon P400 title 'DOMESTIC WATER' (38 pt Trebuchet) is 106.1 mm in
    Revit's PDF, 102.2 mm kerned by Chromium (WA / AT pairs); unkerned, the sheet's words within 0.25 mm go 81 -> 92 pct and ink P .914 -> .950.
    font-kerning is inherited by every text. RVT_TEXT_NOKERN=0: browser default (kerned)."""
    return ' style="font-kerning:none"' if os.environ.get('RVT_TEXT_NOKERN', '1') == '1' else ''


class SVG:
    def __init__(self, extent, styler=None, margin_mm=0):
        x0, y0, x1, y1 = extent
        self.x0, self.y1 = x0, y1
        self.w = (x1 - x0) * FT_MM; self.h = (y1 - y0) * FT_MM
        self.sty = styler; self.parts = []
        self.edge = None                    # (x, y) mm: image-export edge clamp, see edge_clamp()

    def edge_clamp(self):
        """Revit 2020 / 2021 sheet IMAGE export (the oracles of files older than 2022) draws ink lying on the right / bottom sheet edge INTO the
        image's last pixel column / row: the title block frame at x = 840 mm prints at pixel 4959 of a 4960 px wide 150 dpi image, where our
        vector frame rasterises one column further out (pixel 4960, off Revit's image). From then on geometry within 1 px (150 dpi) of the
        right / bottom edge is drawn 1 px inside (34 public PNG-oracle sheets, simulated: R .907 -> .927, P +.001, none down)."""
        px = 25.4 / 150; self.edge = (self.w - px, self.h - px)

    def P(self, p):
        x, y = (p[0] - self.x0) * FT_MM, (self.y1 - p[1]) * FT_MM
        if self.edge:
            h_ = 0.5 * 25.4 / 150                                       # top / left: a thin frame line ON the edge inks pixel 0 only faintly in our
            if -0.01 <= x < h_: x = h_                                  # raster; Revit's image has it solid in row / column 0 (2020 Residential top border)
            if -0.01 <= y < h_: y = h_
            if self.edge[0] < x <= self.w + 0.01: x = self.edge[0]
            if self.edge[1] < y <= self.h + 0.01: y = self.edge[1]
        return (x, y)

    def path_d(self, pts, close=False):
        s = ' '.join(('M' if i == 0 else 'L') + '%.3f %.3f' % self.P(p) for i, p in enumerate(pts))
        return s + (' Z' if close else '')

    def prim(self, p, style=None):
        t = p['t']; eid = p.get('elem')
        da = ' data-e="%s"' % eid if eid is not None else ''
        if t == 'line':
            st = style or (self.sty.line(p.get('gs')) if self.sty else {'w': 0.18, 'rgb': [0, 0, 0], 'dash': None})
            dash = ' stroke-dasharray="%s"' % ','.join('%.2f' % d for d in st['dash']) if st.get('dash') else ''
            self.parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.3f"%s stroke-linecap="round" stroke-linejoin="round"%s/>' % (self.path_d(p['pts']), _rgb(st['rgb']), max(st['w'], p.get('w_min') or 0.0, SHEET_MIN_W), dash, da))
        elif t == 'fill':
            d = ' '.join(self.path_d(l, True) for l in (p.get('loops') or []) if l)
            if not d: return
            c = color(p['color']) if isinstance(p.get('color'), int) else p.get('color')
            self.parts.append('<path d="%s" fill="%s" fill-rule="evenodd" stroke="none"%s/>' % (d, _rgb(c), da))
        elif t == 'text':
            self.text(p, da)
        elif t == 'image' and p.get('uri'):
            cx, cy = p['center']; w, h = p['w'], p['h']
            a = self.P((cx - w / 2, cy + h / 2))
            rot = ''
            if abs(p.get('angle') or 0) > 1e-3:
                c = self.P((cx, cy)); rot = ' transform="rotate(%.3f %.3f %.3f)"' % (-math.degrees(p['angle']), c[0], c[1])
            self.parts.append('<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" href="%s" preserveAspectRatio="none"%s%s/>' % (a[0], a[1], w * FT_MM, h * FT_MM, p['uri'], rot, da))

    def text(self, p, da=''):
        if not p.get('text') or p.get('origin') is None: return
        size_mm = revit_pt((p.get('size') or 0.0098) * FT_MM * EM, p.get('font'), p.get('pt_exact'))
        x, y = self.P(p['origin'])
        if os.environ.get('RVT_DBG_TEXT') and os.environ['RVT_DBG_TEXT'] in p['text']: print('DBGTEXT',{a:b for a,b in p.items() if a!='uri'},flush=True)
        ang = 0.0
        if p.get('x'): ang = -math.degrees(math.atan2(p['x'][1], p['x'][0]))
        lines = p['text'].split('\n')
        ha = {0: 'start', 1: 'middle', 2: 'end'}.get(p.get('halign') or 0, 'start')
        lh = size_mm * line_pitch(p.get('font'))
        if p.get('anchor') and 'rtf' not in p:           # (a list-valued anchor = the control API's world point, not the alignment flag; saved-graphics rich text carries 'rtf')
            # notes/labels: origin is the anchor point on the alignment side; vertical: top / middle / bottom of the text block
            dx = 0.0
            bw_ = (p.get('box') or [0, 0])[0] * FT_MM
            if p.get('label') and bw_ > 1.0 and not p.get('nowrap') and os.environ.get('RVT_TB_LABELWRAP', '1') == '1':
                from .viewdraw import wrap_text       # title block labels wrap at their layout box width (Residential cover: 'Enter address here' on two lines)
                lines = wrap_text('\n'.join(lines), bw_ / (p.get('width_scale') or 1.0), size_mm, p.get('font') or 'Arial', bool(p.get('bold'))).split('\n')
            n = len(lines)
            bh_ = (p.get('box') or [0, 0])[1] * FT_MM
            if p.get('label') and n > 1 and bh_ > 0 and bw_ > 1.0 and os.environ.get('RVT_TB_LABELWRAP', '1') == '1' and bh_ / n >= size_mm * 1.05: lh = bh_ / n        # line pitch from the stored label box height
            sl_ = box_slack(p, size_mm, p.get('font'))
            if n > 1 and sl_:                                                  # several lines (wrapped label): the slack is what the whole block leaves free in the box, not what one line leaves
                ml_ = (p['box'][1] * FT_MM - (n - 1) * lh - (1.17 if 'trebuchet' in (p.get('font') or '').lower() else 1.15) * size_mm) / 2
                if not ((p.get('valign') or 0) == 0 and ml_ < 0 and os.environ.get('RVT_TB_TOPGROW', '1') == '1') \
                        and not (p.get('valign') == 2 and ml_ < 0 and os.environ.get('RVT_TB_BOTGROW', '1') == '1'): sl_ = ml_
                # a bottom-aligned label wrapped past its box grows upward: its last line stays where the one-line text sits (Revit 2022 / 2023
                # PDF rst_advanced S-3.0 viewport titles 'TYPICAL BOLTED MOMENT' / 'CONNECTION': last baseline 958.4 pt = one-line position,
                # ours was lh / 2 = 7.2 pt lower with the block slack). RVT_TB_BOTGROW=0: block slack (old)
                # a top-aligned label wrapped past its one-line box grows downward: its first line stays where the one-line text sits
                # (Revit 2024 PDF Snowdon Plumbing P106 'PLAN - ROOF' / 'SANITARY': first line top 1782.9 pt as P100's one-line title)
            first = first_baseline(p.get('valign'), n, lh, size_mm, p.get('font'), sl_)
        else:
            # saved-graphics rich text: origin = top-left of the layout box (?), alignment inside the box
            bw = (p.get('box') or [0, 0])[0] * FT_MM
            dx = {0: 0, 1: bw / 2, 2: bw}.get(p.get('halign') or 0, 0) if bw else 0
            to_ = p.get('text_off') or [0, 0]; tbx = p.get('text_box') or [0, 0]
            if len(lines) == 1 and tbx[0] > 0 and to_[0] and os.environ.get('RVT_TB_TEXTOFF', '1') == '1':
                dx = to_[0] * FT_MM; ha = 'start'                 # Revit stores the aligned text's left edge inside the layout box (cover sheet URL: centred in the cell, not right-aligned)
            if len(lines) > 1 and tbx[1] > 0 and os.environ.get('RVT_TB_TEXTOFF', '1') == '1' and tbx_pitch_ok(tbx[1] * FT_MM / len(lines), size_mm, p.get('font')): lh = tbx[1] * FT_MM / len(lines)      # line pitch from the stored text height (consultant blocks 1.56 x size: 64 px not 69 px of the 3000 px cover sheet export)
            first = rtf_first(size_mm, p.get('font'))
            if bw > 1.0 and not p.get('nowrap') and p['text'].count(' ') >= 3:      # short labels ('Drawn By') overflow in a fallback font like Revit's does not wrap them
                # rich text in a layout box (title block labels): lines wrap at the box width like Revit's text
                from .viewdraw import wrap_text
                lines0 = lines
                lines = wrap_text('\n'.join(lines), bw / (p.get('width_scale') or 1.0 if os.environ.get('RVT_TB_WS', '1') == '1' else 1.0), size_mm, p.get('font') or 'Arial', bool(p.get('bold'))).split('\n')
                r_it = p.get('runs')
                if os.environ.get('RVT_WRAP_ITALIC', '1') == '1' and r_it and len(r_it) == len(lines0) and any(rl and all(i_ for t_, b_, i_ in rl if t_.strip()) for rl in r_it):
                    # all-italic paragraphs wrap with the italic face (Snowdon consultant block 'Project Management & Architectural Modeling:': Revit wraps before 'Architectural', 111.2 mm italic vs 110.2 mm box)
                    bw_i = bw / (p.get('width_scale') or 1.0 if os.environ.get('RVT_TB_WS', '1') == '1' else 1.0); lines = []
                    for para, rl in zip(lines0, r_it):
                        it_ = bool(rl) and all(i_ for t_, b_, i_ in rl if t_.strip())
                        lines += wrap_text(para, bw_i, size_mm, p.get('font') or 'Arial', bool(p.get('bold')), italic=it_).split('\n')
                if len(lines) != len(lines0) and os.environ.get('RVT_RTF_WRAPFIX', '1') == '1':
                    if len(lines0) > 1 and tbx[1] > 0 and os.environ.get('RVT_TB_TEXTOFF', '1') == '1' and (os.environ.get('RVT_TB_WRAPPITCH_OK', '1') != '1' or tbx_pitch_ok(tbx[1] * FT_MM / len(lines), size_mm, p.get('font'))): lh = tbx[1] * FT_MM / len(lines)      # pitch = stored text height over the WRAPPED line count (General Notes: 14 lines, 6.75 pt at 6 pt)
                    r0 = p.get('runs')
                    if r0 and len(r0) == len(lines0) and [''.join(r[0] for r in rl) for rl in r0] == lines0 and os.environ.get('RVT_RTF_RUNSWALK', '1') == '1':
                        # RVT_RTF_RUNSWALK (default 1): carry the runs over the lines actually wrapped above, not a fresh regular-face wrap (Snowdon cover consultant
                        # block: the italic paragraph wraps with the italic face, the regular re-wrap differed, so every run was dropped and the block printed regular)
                        nr = _walk_runs(lines0, r0, lines)
                        if nr is not None: p = dict(p); p['runs'] = nr
                    elif r0 and len(r0) == len(lines0) and [''.join(r[0] for r in rl) for rl in r0] == lines0:      # carry bold / italic runs over the wrapped lines
                        nr = []
                        for pi, para in enumerate(lines0):
                            st = [(b_, i_) for t_, b_, i_ in r0[pi] for _ in t_]
                            wl = _wrap_para(para, bw / (p.get('width_scale') or 1.0 if os.environ.get('RVT_TB_WS', '1') == '1' else 1.0), size_mm, p.get('font') or 'Arial', bool(p.get('bold')))
                            pos = 0
                            for ln in wl:
                                seg = []
                                for jj, ch in enumerate(ln):
                                    sv = st[min(pos + jj, len(st) - 1)] if st else (False, False)
                                    if seg and seg[-1][1:] == list(sv): seg[-1][0] += ch
                                    else: seg.append([ch, sv[0], sv[1]])
                                nr.append([tuple(x) for x in seg]); pos += len(ln) + 1
                        if len(nr) == len(lines): p = dict(p); p['runs'] = nr
        fam = font_stack(p.get('font'))
        wt = ' font-weight="bold"' if p.get('bold') else ''
        it = ' font-style="italic"' if p.get('italic') else ''
        wsc = (p.get('width_scale') or 1.0) if os.environ.get('RVT_TB_WS', '1') == '1' else 1.0
        if abs(wsc - 1.0) > 1e-6: dx = dx / wsc
        runs = p.get('runs')
        if runs and len(runs) == len(lines) and [''.join(r[0] for r in rl) for rl in runs] == lines and os.environ.get('RVT_RTF_RUNS', '1') == '1':
            tsp = tspans(lines, dx, first, lh, runs)          # bold / italic runs of saved rich text (Snowdon consultant blocks)
        else: tsp = tspans(lines, dx, first, lh)
        self.parts.append('<text xml:space="preserve" transform="translate(%.3f %.3f) rotate(%.3f)%s" font-family="%s" font-size="%.3f" text-anchor="%s"%s%s fill="#000"%s>%s</text>' % (x, y, ang, (' scale(%.4f 1)' % wsc) if abs(wsc - 1.0) > 1e-6 else '', html.escape(fam), size_mm, ha, wt, it, da, tsp))

    def rect(self, x0, y0, x1, y1, stroke='#999', w=0.25, dash='2,1'):
        a = self.P((x0, y1)); b = self.P((x1, y0))
        self.parts.append('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="none" stroke="%s" stroke-width="%.2f" stroke-dasharray="%s"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], stroke, w, dash))

    def raw(self, s): self.parts.append(s)

    def tostring(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.3f %.3f"%s>\n<rect width="100%%" height="100%%" fill="#fff"/>\n' % (self.w, self.h, self.w, self.h, NOKERN_ATTR())
                + '\n'.join(self.parts) + '\n</svg>\n')


def drawing_svg(dr, styler):
    s = SVG(dr['extent'], styler)
    for p in dr['prims']: s.prim(p)
    for vp in dr.get('viewports', []):
        c = vp.get('content')
        if c: s.raw(c(s) if callable(c) else c)
        else:
            o = vp['vp']['offset']
            s.raw('<circle cx="%.2f" cy="%.2f" r="2" fill="none" stroke="#c00" stroke-width="0.3"/>' % s.P(o))
            s.text({'text': '%s (1:%s)' % (vp['view']['name'], vp['view']['scale']), 'origin': [o[0], o[1] - 0.02, 0], 'size': 2.5 / FT_MM})
    return s.tostring()
