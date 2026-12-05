"""2D saved graphics (partition channel 103 GElement trees) -> drawing primitives in the element's own coordinates (feet).
Primitive dicts:
  {'t':'line','pts':[[x,y,z],...],'gs':gstyle}            polyline (lines, arcs sampled, polylines)
  {'t':'fill','loops':[[[x,y,z],...]],'pattern':id,'color':rgb|None,'gs':gstyle}
  {'t':'text','text':str,'origin','x','y','size','font','halign','valign','bold','italic','box':(w,h) ft,'gs'}
  {'t':'image','symbol':id,'transform':(R,o),'scale':(sx,sy)}
Each primitive also carries 'cond': list of view conditions met on the way down (GConditionDir/Int...), evaluated by the caller."""
import math, re
import os
import numpy as np
from .reader import ob

ARC_SEG = math.radians(5)



import os as _os
RTF_SYMBOLS = {'endash': '\u2013', 'emdash': '\u2014', 'bullet': '\u2022', 'lquote': '\u2018', 'rquote': '\u2019', 'ldblquote': '\u201c',
               'rdblquote': '\u201d', 'emspace': '\u2003', 'enspace': '\u2002'}      # RTF symbol control words (Snowdon cover: 'Auto \\endash Internal Origin')

def rtf_text(raw):
    """minimal RTF -> plain text (\\par -> newline, \\'xx, \\uN, groups for font/colour tables dropped)"""
    if raw is None: return ''
    if isinstance(raw, (bytes, bytearray)): s = raw.decode('latin1', 'replace')
    else:
        s = str(raw)
        if s.startswith("b'") or s.startswith('b"'):
            try:
                import ast; s = ast.literal_eval(s).decode('latin1', 'replace')
            except Exception: pass
    s = s.replace('\x00', '')
    out = []; i = 0; depth = 0; skip_depth = None; n = len(s)
    it_on = it_off = False; respace = _os.environ.get('RVT_RTF_IRESPACE', '1') == '1'
    while i < n:
        ch = s[i]
        if ch == '{':
            depth += 1
            m = re.match(r'\{\\(\*|fonttbl|colortbl|stylesheet|info)', s[i:])
            if m and skip_depth is None: skip_depth = depth
            i += 1; continue
        if ch == '}':
            if skip_depth == depth: skip_depth = None
            depth -= 1; i += 1; continue
        if skip_depth is not None: i += 1; continue
        if ch == '\\':
            m = re.match(r"\\'([0-9a-fA-F]{2})", s[i:])
            if m: out.append(bytes([int(m.group(1), 16)]).decode('cp1252', 'replace')); i += 4; continue
            m = re.match(r'\\u(-?\d+) ?\??', s[i:])
            if m: out.append(chr(int(m.group(1)) % 65536)); i += len(m.group(0)); continue
            m = re.match(r'\\([a-z]+)(-?\d+)? ?', s[i:])
            if m:
                w = m.group(1)
                if w in ('par', 'line'): out.append('\n')
                elif w == 'tab': out.append('\t')
                elif w == 'i':
                    # same delimiter-space rule as rtf_styled (RVT_RTF_IRESPACE): both texts must agree or the bold / italic runs are dropped
                    on = m.group(2) != '0'
                    if it_on and not on: it_off = True
                    it_on = on
                    if respace and on and it_off and out and out[-1] != '\n' and m.group(0).endswith(' '): out.append(' ')
                elif w in RTF_SYMBOLS and _os.environ.get('RVT_RTF_SYMBOLS', '1') == '1': out.append(RTF_SYMBOLS[w])
                i += len(m.group(0)); continue
            if i + 1 < n and s[i + 1] in '\\{}': out.append(s[i + 1]); i += 2; continue
            i += 2; continue
        if ch in '\r\n': i += 1; continue
        out.append(ch); i += 1
    return ''.join(out).rstrip('\n ')


def rtf_indents(raw):
    """left indent of each line of rtf_text(raw), in twips: the paragraph's \\liN as it stands at its \\par (paragraph properties hold for the
    whole paragraph, wherever they appear in it), reset by \\pard; None when every line is at 0. Snowdon cover sheet 'How to use this
    project': model names at \\li1440 = 1 inch; a numbered list \\fi-360\\li720 prints its numbers at 720 in Revit's PDF, so the first-line
    indent \\fi is not applied (RVT_RTF_FI=1 applies it)"""
    import os
    if raw is None: return None
    if isinstance(raw, (bytes, bytearray)): s = raw.decode('latin1', 'replace')
    else:
        s = str(raw)
        if s.startswith("b'") or s.startswith('b"'):
            try:
                import ast; s = ast.literal_eval(s).decode('latin1', 'replace')
            except Exception: pass
    s = s.replace('\x00', '')
    use_fi = os.environ.get('RVT_RTF_FI', '0') == '1'
    li = fi = 0; out = []; nl = 0; i = 0; depth = 0; skip = None; n = len(s); stack = []
    def close(): out.extend([li + (fi if use_fi and k == 0 else 0) for k in range(nl + 1)])
    while i < n:
        ch = s[i]
        if ch == '{':
            depth += 1; stack.append((li, fi))
            if re.match(r'\{\\(\*|fonttbl|colortbl|stylesheet|info)', s[i:]) and skip is None: skip = depth
            i += 1; continue
        if ch == '}':
            if skip == depth: skip = None
            if stack and depth > 1: li, fi = stack.pop()
            elif stack: stack.pop()
            depth -= 1; i += 1; continue
        if skip is not None: i += 1; continue
        if ch == '\\':
            m = re.match(r'\\([a-z]+)(-?\d+)? ?', s[i:])
            if m:
                w, prm = m.group(1), m.group(2)
                if w == 'par': close(); nl = 0
                elif w == 'line': nl += 1
                elif w == 'pard': li = fi = 0
                elif w == 'li': li = int(prm or 0)
                elif w == 'fi': fi = int(prm or 0)
                i += len(m.group(0)); continue
            i += 2; continue
        i += 1
    close()
    k = len(rtf_text(raw).split('\n'))
    out = out[:k]
    return out if any(out) else None


def rtf_list_lines(raw):
    """True for each line of rtf_text(raw) that belongs to a numbered / bulleted list paragraph (one carrying a {\\pntext ...} group)"""
    if raw is None: return None
    s = raw.decode('latin1', 'replace') if isinstance(raw, (bytes, bytearray)) else str(raw)
    s = s.replace('\x00', '')
    k = len(rtf_text(raw).split('\n'))
    out = []; cur = False; nl = 0
    for m in re.finditer(r'\{\\pntext|\\(par|line)(?![a-z])', s):
        if m.group(0).startswith('{'): cur = True; continue
        if m.group(1) == 'line': nl += 1; continue
        out.extend([cur] * (nl + 1)); cur = False; nl = 0
    out.extend([cur] * (nl + 1))
    return out[:k]


def rtf_styled(raw):
    """RTF -> lines of (text, bold, italic) runs (\\b / \\i toggles, \\par / \\line break lines, braces scope the toggles); None when no run is bold or italic"""
    if raw is None: return None
    if isinstance(raw, (bytes, bytearray)): s = raw.decode('latin1', 'replace')
    else:
        s = str(raw)
        if s.startswith("b'") or s.startswith('b"'):
            try:
                import ast; s = ast.literal_eval(s).decode('latin1', 'replace')
            except Exception: pass
    s = s.replace('\x00', '')
    lines = [[]]; b = i_ = False; stack = []; skip = None; depth = 0; k = 0; n = len(s); buf = []; styled = False
    i_off = False; respace = _os.environ.get('RVT_RTF_IRESPACE', '1') == '1'
    def flush():
        if buf: lines[-1].append((''.join(buf), b, i_)); buf.clear()
    while k < n:
        ch = s[k]
        if ch == '{':
            depth += 1; stack.append((b, i_))
            if re.match(r'\{\\(\*|fonttbl|colortbl|stylesheet|info)', s[k:]) and skip is None: skip = depth
            k += 1; continue
        if ch == '}':
            flush()
            if skip == depth: skip = None
            if stack: b, i_ = stack.pop()
            depth -= 1; k += 1; continue
        if skip is not None: k += 1; continue
        if ch == '\\':
            m = re.match(r"\\'([0-9a-fA-F]{2})", s[k:])
            if m: buf.append(bytes([int(m.group(1), 16)]).decode('cp1252', 'replace')); k += 4; continue
            m = re.match(r'\\u(-?\d+) ?\??', s[k:])
            if m: buf.append(chr(int(m.group(1)) % 65536)); k += len(m.group(0)); continue
            m = re.match(r'\\([a-z]+)(-?\d+)? ?', s[k:])
            if m:
                w = m.group(1); prm = m.group(2)
                if w in ('par', 'line'): flush(); lines.append([])
                elif w == 'b': flush(); b = prm != '0'; styled = styled or b
                elif w == 'i':
                    flush(); on = prm != '0'
                    if i_ and not on: i_off = True
                    i_ = on; styled = styled or i_
                    # Revit (RichEdit) keeps the delimiter as a space when italic comes back on mid-line after an
                    # earlier \i0 (Snowdon title block 'Planning\i :' prints 'Planning :' at 12.5 pt; a first \i does not)
                    if respace and on and i_off and lines[-1] and m.group(0).endswith(' '): buf.append(' ')
                elif w == 'tab': buf.append('\t')
                elif w in RTF_SYMBOLS and _os.environ.get('RVT_RTF_SYMBOLS', '1') == '1': buf.append(RTF_SYMBOLS[w])
                k += len(m.group(0)); continue
            if k + 1 < n and s[k + 1] in '\\{}': buf.append(s[k + 1]); k += 2; continue
            k += 2; continue
        if ch in '\r\n': k += 1; continue
        buf.append(ch); k += 1
    flush()
    while lines and not lines[-1]: lines.pop()
    return lines if styled else None


def rtf_runs(raw):
    """font size of the first run in half-points (\\fsN), bold/italic flags (best effort)"""
    s = raw.decode('latin1', 'replace') if isinstance(raw, (bytes, bytearray)) else str(raw)
    fs = re.search(r'\\fs(\d+)', s)
    return {'fs': int(fs.group(1)) if fs else None, 'bold': '\\b ' in s or '\\b\\' in s, 'italic': '\\i ' in s}


def arc_pts(c, r, x, y, t0, t1, rx=None):
    c = np.asarray(c, float); x = np.asarray(x, float); y = np.asarray(y, float)
    ry = r; rx = r if rx is None else rx
    n = max(2, int(math.ceil(abs(t1 - t0) / ARC_SEG)) + 1)
    return [(c + rx * math.cos(t) * x + ry * math.sin(t) * y).tolist() for t in np.linspace(t0, t1, n)]


_IDX = [False, None]


def _index_fn():
    """Rust handle indexer (rvt_fast.index_handles: same dict, same node objects, 3.5x), None when unavailable"""
    if not _IDX[0]:
        _IDX[0] = True
        try:
            import os, sys
            p = os.path.expanduser('~/src/rvt-core/python')
            if os.path.isdir(p) and p not in sys.path: sys.path.append(p)
            import rvt_fast
            _IDX[1] = rvt_fast.index_handles
        except Exception: _IDX[1] = None
    return _IDX[1]


import collections as _co
UNKNOWN_CLASSES = _co.Counter()          # graphic node classes the collector does not know (reported in the view stats)



def nurbs_points(o, n=None):
    """GNurbSpline -> polyline: rational de Boor evaluation of m_ctrlPoints (m_Point, m_w), m_Knots, m_Degree over m_endParams"""
    deg = int(o.get('m_Degree') or 3); cps = o.get('m_ctrlPoints') or []; kn = [float(k) for k in o.get('m_Knots') or []]
    P = np.array([c['m_Point'] for c in cps], float); W = np.array([float(c.get('m_w', 1.0)) for c in cps], float)
    if len(P) < 2 or len(kn) != len(P) + deg + 1: return [P[0].tolist(), P[-1].tolist()] if len(P) >= 2 else []
    t0, t1 = [float(x) for x in (o.get('m_endParams') or [kn[deg], kn[len(P)]])]
    if n is None:
        n = int(min(max(8, 4 * len(P)), 96))
    Pw = np.concatenate([P * W[:, None], W[:, None]], 1)
    out = []
    for t in np.linspace(t0, t1, n):
        k = deg
        while k < len(P) - 1 and t >= kn[k + 1]: k += 1
        d = [Pw[j + k - deg].copy() for j in range(deg + 1)]
        for r in range(1, deg + 1):
            for j in range(deg, r - 1, -1):
                den = kn[j + 1 + k - r] - kn[j + k - deg]
                a = 0.0 if abs(den) < 1e-12 else (t - kn[j + k - deg]) / den
                d[j] = (1 - a) * d[j - 1] + a * d[j]
        v = d[deg]; out.append((v[:3] / (v[3] or 1.0)).tolist())
    return out


GTEXT_EM = float(os.environ.get('RVT_GTEXT_EM', str(1.15 / 0.72)))      # m_height (Arial line box, 1.15 em) / text size (prims carry size x 0.72: printed = size / 0.72)

GTEXT_ALIGN = {0: 0, 126: 1}
GTEXT_VALIGN = {0: 0, 126: 1}      # 0: m_point = top-left (table cells within 1 pt); 126: middle (heading box 52 % down from its top)      # m_textAlign: 0 left; 126 centred on m_point (Revit 2022 PDF rst_basic S204 'Continuous footing (1178029)' / 'Position: 1.1.1': shifted half their width)


class Collector:
    def _gtext_pdf(self, var):
        """True when the PDF-export layout of imported CAD text applies (switch var: '1' on, '0' off, 'auto' = files from RVT_GTEXT_CELL_MINYEAR
        (2022) on). Revit 2020 / 2021 have no PDF exporter; their oracles are image exports (GDI raster), whose text layout fits the old rules."""
        m = os.environ.get(var, 'auto')
        if m in ('0', '1'): return m == '1'
        if not hasattr(self, '_gtext_year'):
            from .gcsched import file_year
            self._gtext_year = file_year(getattr(getattr(self, 'f', None), 'fn', None) or '')
        return self._gtext_year is None or self._gtext_year >= int(os.environ.get('RVT_GTEXT_CELL_MINYEAR', '2022'))

    def _gtext_em(self):
        """m_height / printed size of imported CAD text. Revit 2022+ PDF export sizes it by the Arial GDI cell (win ascent + descent 1.1172 em):
        rst_basic S204 2022 / 2023, 57 texts print 16 / 20 / 30 pt where m_height / 1.15 gave 15.50 / 19.50 / 29.00, baselines 0.5 pt lower
        (P +.001, R +.005, words 273 -> 276). RVT_GTEXT_CELL=auto keeps 1.15 for files older than RVT_GTEXT_CELL_MINYEAR (2022): their only oracle
        is Revit 2020 / 2021's image export (no PDF exporter; 2020 S204 PNG P .910 -> .890 with the cell size), an oracle-path split, not PDF behaviour."""
        if 'RVT_GTEXT_EM' in os.environ: return GTEXT_EM
        return 1.1172 / 0.72 if self._gtext_pdf('RVT_GTEXT_CELL') else GTEXT_EM

    def __init__(self, f, cond_ok=None):
        self.f = f; self.prims = []; self.unknown = {}
        self.cond_ok = cond_ok or (lambda conds: True)

    def collect(self, rec):
        fields = rec['fields'] if isinstance(rec, dict) and 'fields' in rec else rec
        self.handles = {}
        self._index(fields)
        for n in fields.get('m_subNodes') or []: self.node(n, [], None)
        return self.prims

    def _index(self, x):
        fn = _index_fn()
        if fn is not None:
            try: self.handles.update(fn(x)); return
            except Exception: pass
        self._index_py(x)

    def _index_py(self, x):
        if isinstance(x, dict):
            if 'handle' in x and 'obj' in x and isinstance(x.get('handle'), int) and x['handle'] != 0xFFFFFFFF: self.handles[x['handle']] = x
            for v in x.values(): self._index_py(v)
        elif isinstance(x, list):
            for v in x: self._index_py(v)

    def deref(self, x):
        if isinstance(x, dict) and set(x) == {'ref'}: return self.handles.get(x['ref'])
        return x

    def node(self, n, conds, gs):
        n = self.deref(n)
        if not isinstance(n, dict) or 'obj' not in n: return
        cls = self.f.tagname(n.get('ptr')); o = n['obj']
        if not isinstance(o, dict): return
        gi = o.get('m_GInfo') or {}
        g = gi.get('m_categoryId')
        g = self.f.eid(g) if g is not None else -1
        if g == -1: g = gs
        if cls in ('GFilter', 'GGroup', 'GNode'):
            cs = conds + [dict(ob(c), _class=self.f.tagname(c.get('ptr'))) for c in (o.get('m_oConditions') or []) if isinstance(c, dict)]
            if not self.cond_ok(cs): return
            for s in o.get('m_subNodes') or []: self.node(s, cs, g)
            return
        p = {'cond': conds, 'gs': g, 'tag': gi.get('m_tag'), 'flags': gi.get('m_flags')}
        if cls == 'GLine':
            orr = np.asarray(o['m_origin'], float); d = np.asarray(o['m_dirVec'], float); t0, t1 = o['m_endParams']
            self.prims.append(dict(p, t='line', pts=[(orr + d * t0).tolist(), (orr + d * t1).tolist()]))
        elif cls == 'GArc':
            t0, t1 = o['m_endParams']
            if abs(t1 - t0) < 1e-12: t1 = t0 + 2 * math.pi             # unbounded arc = full circle (elevation marker body '12.5mm Circle')
            pts = arc_pts(o['m_center'], o['m_radius'], o['m_xVec'], o['m_yVec'], t0, t1)
            self.prims.append(dict(p, t='fill' if o.get('m_bFilled') else 'line', pts=pts, loops=[pts] if o.get('m_bFilled') else None))
        elif cls == 'GEllipse':
            t0, t1 = o.get('m_endParams', [0, 2 * math.pi])
            if abs(t1 - t0) < 1e-12: t1 = t0 + 2 * math.pi
            ry_ = o.get('m_radiusY', o.get('m_radius', o.get('m_yLen'))); rx_ = o.get('m_radiusX', o.get('m_xLen'))      # newer files: m_xLen / m_yLen semi axes
            pts = arc_pts(o['m_center'], ry_, o['m_xVec'], o['m_yVec'], t0, t1, rx=rx_)
            self.prims.append(dict(p, t='line', pts=pts))
        elif cls == 'GPolyLine':
            pts = [list(map(float, q)) for q in o['m_coord']]
            if o.get('m_bFilled'): self.prims.append(dict(p, t='fill', loops=[pts], pattern=None, color=None))
            else: self.prims.append(dict(p, t='line', pts=pts))
        elif cls == 'GRichText':
            raw = o.get('m_arrRtfRawData')
            x = (o.get('m_modelXUnitVec') or {}).get('m_xyz'); y = (o.get('m_modelYUnitVec') or {}).get('m_xyz')
            self.prims.append(dict(p, t='text', text=rtf_text(raw), rtf=rtf_runs(raw) if raw is not None else {}, runs=rtf_styled(raw), origin=(o.get('m_modelOrigin') or {}).get('m_xyz'), x=x, y=y,
                                   size=o.get('m_defaultFontSize'), font=o.get('m_defaultFontName'), halign=o.get('m_defaultHorizontalTextAlignment'), valign=o.get('m_defaultVerticalTextAlignment'),
                                   bold=o.get('m_isDefaultFontBold'), italic=o.get('m_isDefaultFontItalic'), width_scale=o.get('m_widthScale'), color=o.get('m_defaultTextColor'),
                                   box=[(o.get('m_layoutWidthHimetric') or 0) / 1e5 / 0.3048, (o.get('m_layoutHeightHimetric') or 0) / 1e5 / 0.3048],
                                   text_box=[(o.get('m_textWidthHimetric') or 0) / 1e5 / 0.3048, (o.get('m_textHeightHimetric') or 0) / 1e5 / 0.3048],
                                   text_off=[(o.get('m_textHorzOffsetHimetric') or 0) / 1e5 / 0.3048, (o.get('m_textVertOffsetHimetric') or 0) / 1e5 / 0.3048],
                                   model_to_sheet=o.get('m_modelToSheetScale'), opaque=not o.get('m_transparentBackground', 1)))
        elif cls == 'GText' and os.environ.get('RVT_GTEXT', '1') == '1':
            # plain text of an imported CAD drawing (MasterImportSymbol graphics: rst_basic S202 / S204 rebar tables, Revit 2022 PDF prints them)
            txt = ''.join((ob(fr) or {}).get('m_text') or '' for fr in o.get('m_textFragments') or [])
            if txt.strip():
                fn = None
                try:
                    fr_ = self.f.rec(self.f.eid(o.get('m_fontId')))
                    fn = ((ob((fr_ or {'fields': {}})['fields'].get('m_pFont')) or {}).get('m_name'))
                except Exception: fn = None
                h = float(o.get('m_height') or 0.0)
                org_, ha_ = o.get('m_point'), GTEXT_ALIGN.get(o.get('m_textAlign') or 0, 0)
                if ha_ == 1 and o.get('m_width') and org_ and o.get('m_baseVec') and self._gtext_pdf('RVT_GTEXT_STOREDW'):
                    # a centred CAD text starts half its STORED width (m_width, the CAD font's measure) left of m_point; Revit's printed glyphs then run
                    # past the far end (2022 PDF rst_basic S204: 'Continuous footing (1178029)' / 'Position: 1.1.1' / 'Number of elements: 1' start
                    # 3.2 / 1.5 / 2.6 pt right of a glyph-centred line; half of printed minus stored width: 3.3 / 1.6 / 2.7 pt)
                    b_ = o['m_baseVec']; w2_ = float(o['m_width']) / 2
                    org_ = [org_[i_] - b_[i_] * w2_ for i_ in range(len(org_))]; ha_ = 0
                self.prims.append(dict(p, t='text', text=txt, origin=org_, x=o.get('m_baseVec'), y=o.get('m_upVec'), size=h / self._gtext_em(), font=fn or 'Arial',
                                       halign=ha_, valign=GTEXT_VALIGN.get(o.get('m_textAlign') or 0, 0), anchor=True, descent=float(o.get('m_descent') or 0.0),
                                       bold=bool(o.get('m_bBold')), italic=bool(o.get('m_bItalic')), width_scale=o.get('m_widthScale'), gtext=True))
        elif cls == 'GImage':
            ii = ob(o.get('m_imageInfo')) or {}
            t = ii.get('m_Trf') or {}
            self.prims.append(dict(p, t='image', symbol=self.f.eid(ii.get('m_symbolId')), R=t.get('m_3x3'), o=t.get('m_or'), scale=[ii.get('m_dWidthScale'), ii.get('m_dHeightScale')]))
        elif cls == 'GFilling':
            face = self.deref(o.get('m_pGFace'))
            loops = self.face_loops(face)
            self.prims.append(dict(p, t='fill', loops=loops, pattern=self.f.eid(o.get('m_patternId')), color=o.get('m_fillColor'), placer=o.get('m_placer'), fill_flags=o.get('m_flags')))
        elif cls == 'GInstance' or (cls == 'GComponentRef' and os.environ.get('RVT_COMPREF', '1') == '1'):      # a nested component reference carries the same instance info (symbol + transform)
            ii = ob(o.get('m_instanceInfo')) or {}
            t = ii.get('m_Trf') or {}
            self.prims.append(dict(p, t='instance', symbol=self.f.eid(ii.get('m_symbolId')), R=t.get('m_3x3'), o=t.get('m_or')))
        elif cls == 'GNurbSpline':
            pts = nurbs_points(o)
            if len(pts) > 1: self.prims.append(dict(p, t='line', pts=pts))
        elif cls == 'Geometry':
            if os.environ.get('RVT_GEO_FILLS', '1') == '1' and self.__dict__.get('_geo_fills_ok', True):
                for fc in o.get('m_pFaces') or []:             # filled-region faces of an annotation family (tag bubble circle): the GFilling hangs off the face, the node walk never reaches it
                    fo = ob(fc) or {}
                    gf = ob(fo.get('m_pGFilling')) or {}
                    if not gf: continue
                    loops = self.face_loops(fc)
                    if loops: self.prims.append(dict(p, t='fill', loops=loops, pattern=self.f.eid(gf.get('m_patternId')), color=gf.get('m_fillColor'), placer=gf.get('m_placer'), fill_flags=gf.get('m_flags'), geo_face=True))
            return                     # B-rep holder (faces referenced by GFilling); solids handled by the 3D path
        else:
            self.unknown[cls] = self.unknown.get(cls, 0) + 1
            if os.environ.get('RVT_DBG_UNK') and cls in os.environ['RVT_DBG_UNK'].split(',') and self.unknown[cls] <= 2: print('DBGUNK', cls, repr(o)[:900], flush=True)
            UNKNOWN_CLASSES[cls] += 1

    def face_loops(self, face):
        """planar face (Face -> EdgeLoops -> Edges) -> 3D loops via the reader's planar B-rep helper"""
        if not isinstance(face, dict): return []
        try:
            import rvt_brep
            h = face.get('handle')
            # find the Geometry node holding this face
            for gh, gn in self.handles.items():
                if self.f.tagname(gn.get('ptr')) != 'Geometry': continue
                g = gn['obj']
                if any(isinstance(fc, dict) and fc.get('handle') == h for fc in g.get('m_pFaces') or []):
                    got = [fr for fr in rvt_brep.planar_faces(g) if fr['handle'] == h]
                    if got and got[0]['loops'] and os.environ.get('RVT_FACE_EDGELOOPS', '1') != '1': return got[0]['loops']
                    base = got[0]['loops'] if got else []
                    ch = _edge_loops(g, h)                      # curved-edge loops the reader drops (circle / rounded tag outlines): chained from every boundary edge
                    return ch if len(ch) > len(base) else base
        except Exception: pass
        return []


def _edge_loops(geo, h):
    """closed loops of face handle h chained from all its boundary edges (3D points in the face plane)"""
    import rvt_brep
    from .scene import Walker
    planes = {}
    for fc in geo.get('m_pFaces') or []:
        fo = ob(fc) or {}
        pl = rvt_brep.plane_of(fo.get('m_pSurf')) if fo.get('m_pSurf') else None
        if pl: planes[fc.get('handle')] = pl
    polys = []
    for ed in geo.get('m_pEdges') or []:
        eo = ob(ed) if isinstance(ed, dict) else None
        if not isinstance(eo, dict): continue
        refs = [r.get('ref') if isinstance(r, dict) else None for r in eo.get('m_pFace') or []]
        side = next((i for i, r in enumerate(refs) if r == h and r in planes), None); fl_ = eo.get('m_firstAndLastEdgePnts') or []
        if side is None or len(fl_) < 2: continue
        try:
            uvs = [ob(fl_[0])['uv'][side]] + [ob(q)['uv'][side] for q in eo.get('m_interiorEdgePnts') or []] + [ob(fl_[1])['uv'][side]]
            polys.append([rvt_brep.uv3d(planes[h], *uv) for uv in uvs])
        except Exception: pass
    return [l for l in Walker._chain_loops(polys) if np.linalg.norm(np.asarray(l[0]) - np.asarray(l[-1])) < 1e-6] if polys else []


def transform_pts(pts, R, o):
    """world = R_cols @ local + o (reader convention: columns of m_3x3 are the basis vectors)"""
    if R is None: return pts
    M = np.asarray(R, float); o = np.asarray(o, float)
    return (np.asarray(pts, float) @ M.T + o).tolist()
