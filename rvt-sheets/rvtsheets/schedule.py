"""Schedules on sheets (ScheduleInstance, title block revision schedules) as sheet primitives.
Definition (DBViewSchedule): m_pSchema {m_pFields [heading, column width, param id, hidden], m_sortFieldArr, m_filterArr, m_categoryId,
m_bInstanceSchedule, m_showTitle, m_showHeaders, m_bFixedHeight, m_altScheduleTitle}, m_pData (section row heights), m_segmentRecords
(fixed height), title/header/body text types. Rows are computed from the elements of the category (instances or types), values from the
reader's parameter values by parameter name. Layout: ScheduleInstance origin = top-left corner (checked against the oracle bbox)."""
import os
import re
import numpy as np
from .reader import ob, path, INVALID

WIN_EM = {'arial': 1.1172, 'trebuchet': 1.1611, 'georgia': 1.1362, 'verdana': 1.2153, 'arial black': 1.4102}     # as svg.WIN_EM: (usWinAscent + usWinDescent) / unitsPerEm
LINE_K = float(os.environ.get('RVT_SCHED_LINEK', '1.15'))      # wrapped-line pitch in em (Arial line box 1.15; was 1.22: Commercial cover sheet PDF 17.25 pt pitch at 12.5 pt text)
LEFT_PAD_H = float(os.environ.get('RVT_SCHED_LEFTPAD_H', '0.0027'))      # merged header-row text 2.3 pt inside the schedule box (Revit PDFs: rst_basic 2022 S001 12.5 pt 88.7 -> 91.0, Commercial 2020 cover 15.5 pt 1872.2 -> 1874.5; was 0.0063 = 5.4 pt)
LEFT_PAD_B = float(os.environ.get('RVT_SCHED_LEFTPAD_B', '0.004'))
PAD_EM = float(os.environ.get('RVT_SCHED_PADEM', '0.32'))      # left cell margin = 0.32 em of the cell text (Commercial A-04 3/32in text: 0.0026 ft, A-00 1/4in Sheet List: 0.0063-0.0067 ft)
BIG_TEXT = 0.015      # ft: schedule text bigger than this (Sheet List 1/4 inch Arial) uses the wider left pad
LEFT_PAD_BIG = float(os.environ.get('RVT_SCHED_LEFTPAD_BIG', '0.0063'))
LEFT_PAD = float(os.environ.get('RVT_SCHED_LEFTPAD', '0.004'))      # left text margin in a schedule cell (ft): Commercial cover sheet Revit PDF prints the sheet-list text 2.0 pt right of the old 0.004


from .filters import ABL_TYPE_PARAM
ANNOTATION_SYMBOLS = -2000150                                            # Generic Annotations


def heading_wider(text, width, em, font, bold=False):
    """a heading wider than its column less 0.004 ft of padding, measured with the font (0.56 em per character without one). The estimate wrapped
    'Base Offset' / 'Top Offset' in Revit 2022 PDF rst_basic S205 where Revit keeps one line (every row 16 pt low). RVT_SCHED_MEASURE=0: estimate."""
    if os.environ.get('RVT_SCHED_MEASURE', '1') == '1':
        try:
            from .viewdraw import _font
            F = _font(font or 'Arial', bold)
        except ImportError: F = None
        if F is not None: return F.getlength(text) / 200.0 * em > width - 0.004
    return len(text) * 0.56 * em > width - 0.004


def char_break(word, width, em, font, bold=False):
    """a one-word heading wider than its column (less 0.004 ft of cell padding) breaks after the last character that fits: [head, rest]; None when
    it fits or has a space (spaces wrap elsewhere). Revit 2022 PDF rme_basic M701: 'Manufacturer' (0.0852 ft at 10.4 pt) in a 0.0833 ft column prints
    'Manufactur' / 'er' and the heading row grows by a line (body 14 pt lower)"""
    if ' ' in word or len(word) < 2 or os.environ.get('RVT_SCHED_CHARWRAP', '1') != '1': return None
    try:
        from .viewdraw import _font
        F = _font(font or 'Arial', bold)
    except ImportError: return None
    if F is None: return None
    wd = lambda t: F.getlength(t) / 200.0 * em
    avail = width - 0.004
    if wd(word) <= avail: return None
    k = len(word) - 1
    while k > 1 and wd(word[:k]) > avail: k -= 1
    return [word[:k], word[k:]]


def split_segment(segments, inst_id, head_h, row_h):
    """a schedule split across placements (view m_segmentRecords: height + instance ids per segment): ((first row, end row or None), height)
    of the placement inst_id; every segment repeats title and headings (head_h) and holds the rows that fit its height, the last one the rest
    (Snowdon Electrical E010 'Meter Bank Schedule': segments 0.396 / 0.167 ft side by side). None when not split or unknown."""
    if not segments or len(segments) < 2 or inst_id is None or not row_h: return None
    k = next((i for i, (h, ids) in enumerate(segments) if inst_id in ids), None)
    if k is None: return None
    caps = [max(1, int((h - head_h) / row_h + 1e-6)) for h, _ in segments]
    a = sum(caps[:k])
    return (a, None if k == len(segments) - 1 else a + caps[k]), segments[k][0]


ROOM_AREA = -1006902


def heading_pitch(font):
    """line pitch (em) of a wrapped column heading: Trebuchet 1.26 (Snowdon Sheet Index PDF), Arial 1.124 (Revit 2024 PDF Snowdon E010
    meter bank 'Total' / 'Connected' / 'Current': 14.05 pt at 12.5 pt; 1.26 put the rows 3.5 pt low)"""
    if 'arial' in (font or 'arial').lower() and os.environ.get('RVT_SCHED_HDR_PITCH', '1') == '1': return 1.124
    return 1.26



CELL_BASE = 0.374      # baseline of a one-line schedule cell above its band bottom, em (Revit 2024 PDFs Snowdon E000/E010/P402, 2022/2023 rme M701)


def row_pitch(font):
    """body row pitch of a gridded schedule in type sizes: Arial 1.917 (Commercial 2020 Door Schedule, Snowdon 2024 Sheet Index: 17.25 pt at 9 pt),
    Trebuchet MS 2.0474 (Revit 2024 PDFs, Snowdon title block revision schedule: body 18.4265 pt at 9 pt and the heading row 27.64 pt at 13.5 pt,
    the same factor at both sizes; we drew 17.25 / 25.88 and so 22 rows where Revit fits 20). RVT_SCHED_ROWFONT=0: 1.917 for every font"""
    if 'trebuchet' in (font or '').lower() and os.environ.get('RVT_SCHED_ROWFONT', '1') == '1': return 2.0474
    return 1.917


def heading_row_growth(font):
    """height (em) a wrapped column heading adds to its row per extra line: Arial 1.164 (Revit 2024 PDF Snowdon E010: 14.55 pt at 12.5 pt for
    2- and 3-line headings, while the lines are drawn 1.124 em apart); other fonts: their line pitch. RVT_SCHED_HDR_GROW=0: line pitch"""
    if 'arial' in (font or 'arial').lower() and os.environ.get('RVT_SCHED_HDR_GROW', '1') == '1': return 1.164
    return heading_pitch(font)

def wrap_words(text, too_wide):
    """greedy word wrap of a heading: as many words per line as fit (too_wide(line) is False)"""
    out, cur = [], ''
    for w in text.split(' '):
        if cur and too_wide(cur + ' ' + w): out.append(cur); cur = w
        else: cur = (cur + ' ' + w) if cur else w
    return out + [cur]


def grid_runs(spans, top):
    """vertical extents of a column line: from the top of the body (or the first data row after bare rows) down to the last data row before a
    bare (group header / footer / blank / grand total) row. spans: [(y top, y bottom, bare)] top to bottom."""
    out = []; cur = top
    for ya, yb, bare in spans:
        if bare:
            if cur is not None and cur > ya + 1e-9: out.append((cur, ya))
            cur = None
        elif cur is None: cur = ya
    if cur is not None and spans and cur > spans[-1][1] + 1e-9: out.append((cur, spans[-1][1]))
    return out


def column_totals(rows, tot):
    """'Calculate totals' fields (m_displayType 1): the sum of the column's numbers, printed with the unit text of its cells
    (Revit 2024 PDF Snowdon E010 Electrical Analytical Load Schedule: '332664 VA' under Apparent Load in each group footer). '' elsewhere."""
    out = []
    for k, on in enumerate(tot):
        if not on: out.append(''); continue
        vals = []; unit = None; dec = 0
        for r in rows:
            c0 = r[k] if k < len(r) else ''; c = str(c0).strip()
            m = re.fullmatch(r'(-?[0-9][0-9,]*(?:\.([0-9]+))?)\s*(.*)', c)
            if not m: continue
            vals.append(float(getattr(c0, 'raw', None) if getattr(c0, 'raw', None) is not None else m.group(1).replace(',', ''))); dec = max(dec, len(m.group(2) or '')); unit = m.group(3) if unit is None else unit
        out.append(('%.*f' % (dec, sum(vals)) + (' ' + unit if unit else '')) if vals else '')
    return out



def cell_text_size(st, sched_font=None):
    """schedule cell text size (feet): the cell style's m_textSize (hundredths of an inch) only when its helper flags the size as overridden
    (m_oHelper.m_fontSize); otherwise the schedule's own font (m_fontIds; 2022 rst_basic S001 note rows: stored 12.0 = 0.12 in, flag 0, schedule
    font 1/8 in, Revit prints 12.5 pt = 1/8 in / 0.72). RVT_CELL_FONTSIZE_FLAG=0: always m_textSize (old)."""
    from .reader import ob
    ts = (st.get('m_textSize') or 12.0) / 100 / 12
    if os.environ.get('RVT_CELL_FONTSIZE_FLAG', '1') != '1' or not sched_font or not sched_font.get('size'): return ts
    hp = ob(st.get('m_oHelper')) or {}
    if 'm_fontSize' not in hp or hp.get('m_fontSize'): return ts
    return float(sched_font['size'])

def heading_aligns(secs):
    """column heading alignment per visible column: m_horizontalAlignment of the body section's heading-row cells (0 left, 1 centre, 2 right).
    Revit 2022 / 2023 PDFs: rme_basic title block revision schedules store 0 (helper override bit set) and print 'No.' / 'Description' / 'Date'
    4.3 pt inside the left of each column; rst_basic stores 1 and prints them centred. [] when absent or RVT_SCHED_HEADALIGN=0 (all centred)."""
    if os.environ.get('RVT_SCHED_HEADALIGN', '1') != '1': return []
    try:
        cells = [ob(c) or {} for c in ob(ob(secs[1])['m_tableCells'][0])['m_arrCells']]
    except Exception:
        return []
    out = []
    for c in cells:
        a = (ob(c.get('m_oTableCellStyle')) or {}).get('m_horizontalAlignment')
        out.append(a if a in (0, 1, 2) else 1)
    return out


class Row(list):
    """a generated schedule row (group footer / blank line / grand total): text runs across the columns, never wraps"""
    kind = 'footer'


_NUM = re.compile(r'^\s*(-?[0-9][0-9,]*(?:\.[0-9]+)?)\s*(.*?)\s*$')


def number_of(v):
    # a cell that keeps its unrounded number (elecload.Num) adds that number: Revit sums before rounding (2024 Snowdon E010 group footers
    # 'Commercial Tenant' 332664 VA, 'Residential' 649811 VA; the printed cells add to 332662 / 649810). RVT_SCHED_RAWSUM=0: printed text
    if isinstance(getattr(v, 'raw', None), (int, float)) and os.environ.get('RVT_SCHED_RAWSUM', '1') == '1': return float(v.raw)
    m = _NUM.match(v) if isinstance(v, str) else None
    return float(m.group(1).replace(',', '')) if m else 0.0


def column_format(vals):
    """(decimals, unit suffix) of a column's numeric texts ('1234 SF' -> (0, 'SF')), None when no cell is a number"""
    ms = [_NUM.match(v) for v in vals if isinstance(v, str)]; ms = [m for m in ms if m]
    if not ms: return None
    dec = max((len(m.group(1).split('.')[1]) if '.' in m.group(1) else 0) for m in ms)
    return dec, ms[0].group(2)


def format_total(x, dec, unit):
    return ('%.*f' % (dec, x)) + (' ' + unit if unit else '')


def group_rows(out, d, nf):
    """rows with Revit's grouping of the FIRST sort field (m_groupingFlags: 2 header, 4 footer, 16 footer title, 64 footer count, 32 blank line;
    Snowdon HVAC M002, Revit 2024 PDF: 'Space Schedule' flags 116 -> 'L4: 12' + blank line, 'Heat Recovery Unit Summary' 52 -> 'L4' + blank
    line) and the grand total row (m_showGrandTotal / Title / Count: 'Grand total: 37'). out: [(eid, sort keys, cells)] sorted."""
    if os.environ.get('RVT_SCHED_GROUPS', '1') != '1': return [r[2] for r in out]
    gf = (d.get('gflags') or [0])[0] if d.get('gflags') else 0
    # the grouped field need not be the first sort field (2024 Snowdon Site G100 'Sheet Index': sort Sheet Sort, Sheet Group (flags 2),
    # Sheet Number; Revit prints 'General' / 'Architectural' headers): group on the first flagged field, a new group whenever it or an outer
    # sort key changes (RVT_SCHED_GROUPANY=0: first field only)
    gi = 0
    if not gf and os.environ.get('RVT_SCHED_GROUPANY', '1') == '1':
        gi = next((i for i, g in enumerate(d.get('gflags') or []) if g), 0); gf = (d.get('gflags') or [0])[gi] if d.get('gflags') else 0
    rows = []
    # fields with 'Calculate totals' (m_displayType 1) print their group's sum in the footer row under their own column, with the column's
    # unit and decimals (Revit 2024 PDF Snowdon HVAC M002 Space Schedule 'Parking: 6 .. 0 SF', Electrical E010 'Commercial Tenant: 8 .. 332664 VA')
    tot = [i for i, fd in enumerate(d.get('fields') or []) if fd.get('total')] if os.environ.get('RVT_SCHED_TOTALS', '1') == '1' else []
    fmt = {i: column_format([r[2][i] for r in out if i < len(r[2])]) for i in tot}
    # a totals column without one numeric cell still prints its group sum, 0 in the field's own unit (Revit 2024 PDF Snowdon HVAC M002 Space
    # Schedule: every Area cell 'Not Enclosed', every group footer '0 SF'); d['zero'] = the field's formatted 0.0 (RVT_SCHED_ZEROTOT=0: no total)
    if os.environ.get('RVT_SCHED_ZEROTOT', '1') == '1':
        for i in tot:
            if fmt[i] is None and (d.get('zero') or {}).get(i): fmt[i] = column_format([d['zero'][i]])
    grp = []
    def footer(title, n):
        txt = (title if gf & 16 else '') + ((': ' if gf & 16 else '') + str(n) if gf & 64 else '')
        cells = [txt] + [''] * (nf - 1)
        for i in tot:
            if fmt[i] is not None and i > 0: cells[i] = format_total(sum(number_of(c[i]) for c in grp if i < len(c)), *fmt[i])
        if gf & 4 and (txt or any(cells[1:])): rows.append(Row(cells))
        grp.clear()
        if gf & 32: b = Row([''] * nf); b.kind = 'blank'; rows.append(b)
    cur = None; n = 0; title = ''
    for eid, sk, cells in out:
        key = sk[gi][0] if len(sk) > gi else None
        brk = tuple(k[0] for k in sk[:gi + 1])
        if gf and cur is not None and brk != cur: footer(title, n); n = 0; grp.clear()
        if gf and (cur is None or brk != cur):
            cur = brk
            # blank values group under an empty title (Revit 2024 PDF Snowdon E010: ': 3', not '0: 3'); numbers print as numbers
            if key and key[2]: title = str(key[2])
            elif key and (key[0] == 0 or os.environ.get('RVT_SCHED_BLANKTITLE', '1') != '1'): title = '%g' % key[1]
            else: title = ''
            if gf & 2 and os.environ.get('RVT_SCHED_GHEADER', '1') == '1':
                h = Row([title] + [''] * (nf - 1)); h.kind = 'header'; rows.append(h)      # group header row, empty for the blank group (E010: 'Commercial Tenant' above its rows)
        rows.append(cells); grp.append(cells); n += 1
    if gf and cur is not None: footer(title, n)
    g = d.get('grand') or (0, 0, 0, '')
    if g[0] and out:
        txt = (g[3] if g[1] else '') + ((': ' if g[1] else '') + str(len(out)) if g[2] else '')
        # the grand total carries the 'Calculate totals' columns and follows the last group footer directly (Revit 2024 PDF Snowdon E010:
        # 'Utility: 2' / 'Grand total: 49 ... 1033304 VA', no blank line between)
        sums = column_totals([r[2] for r in out], [i in tot for i in range(nf)]) if os.environ.get('RVT_SCHED_GRANDSUM', '1') == '1' else []
        if txt or any(sums):
            # the last group's blank line is dropped before the grand total, with or without totals columns (Revit 2024 PDF Snowdon HVAC M002
            # 'Heat Recovery Unit Summary' flags 52: 'L5' footer then 'Grand total: 37' on the next row; RVT_SCHED_GRANDBLANK=0: only with sums)
            nob = any(sums) or os.environ.get('RVT_SCHED_GRANDBLANK', '1') == '1'
            if nob and rows and isinstance(rows[-1], Row) and getattr(rows[-1], 'kind', None) == 'blank': rows.pop()
            r_ = Row([txt] + [''] * (nf - 1)); r_.kind = 'grand'
            for k, v in enumerate(sums):
                if v and k > 0: r_[k] = v
            rows.append(r_)
    return rows


def apply_header_style(fields):
    """Fields without a body-section heading cell take their own heading style alignment (m_oHeaderStyle.m_horizontalAlignment,
    0 left / 1 centre / 2 right). Revit 2022 / 2023 PDFs: every rme_basic schedule stores 0 and prints its headings left ('Level 2 WSHP
    Schedule' on M701, 2.7 pt inside each column), rst_basic stores 1 and centres them. RVT_SCHED_HDRSTYLE=0: centred (old)."""
    if os.environ.get('RVT_SCHED_HDRSTYLE', '1') != '1': return fields
    for f_ in fields:
        if 'head_align' not in f_ and f_.get('hstyle_align') in (0, 1, 2): f_['head_align'] = f_['hstyle_align']
    return fields


class Schedules:
    def __init__(self, composer):
        self.sc = composer; self.f = composer.f; self.doc = composer.doc; self.dec = composer.dec
        self._params = None

    def params(self):
        if self._params is None:
            try: self._params = self.f.params()
            except Exception: self._params = {}
        return self._params

    def old_em(self, d):
        """True for 2020-2021 style files: text em = type size / 0.72 and row pitch 1.917 x type size (Commercial PDFs); False for 2022+ (Snowdon calibration kept)"""
        if os.environ.get('RVT_SCHED_EM', 'new') != 'new': return False
        try:
            from .units import is_2022_plus
            return not is_2022_plus(self.f)
        except Exception: return True

    def em_k(self, d):
        """text em / type size in a schedule: Revit 2022+ files draw schedule text at size / 0.72 like notes (Snowdon PDF: header 15.6 pt vs 3/32in note 11.85 pt = 1.32 ~ 1.33), 2020 files at 1.2 x (Window Schedule PNG: 'x\' - x\"' ink width)"""
        if os.environ.get('RVT_SCHED_FIT', '1') != '1': return 0.8 if d.get('grid_lines', 1) else 1.2
        if d.get('grid_lines') == 0 and os.environ.get('RVT_SCHED_GL', '1') != '1': return 1.2
        if d.get('grid_lines') == 0: return 1 / 0.72      # gridless lists: em = type size / 0.72 (Commercial cover sheet PDF, Sheet List: 1/4in type printed 25 pt = 8.82 mm)
        if os.environ.get('RVT_SCHED_EM', 'new') == 'new': return 1 / 0.72      # Commercial 2020 PDFs: Door Schedule header 4.41 mm / body 3.35 mm, How Do I table 4.41 mm = type size / 0.72 as in 2022+ files
        try:
            from .units import is_2022_plus
            if is_2022_plus(self.f): return 1 / 0.72
        except Exception: pass
        return 1.2

    def font(self, tid):
        tt = self.doc['text_types'].get(self.f.eid(tid)) or {}
        fo = self.doc['fonts'].get(tt.get('font')) or {}
        return fo.get('size') or 3 / 32 / 12, fo.get('name') or 'Arial', tt.get('bold')

    def definition(self, sid):
        r = self.f.rec(sid, 'DBViewSchedule')
        if not r: return None
        fl = r['fields']; sch = ob(fl.get('m_pSchema')) or {}
        fields = []; all_fields = []
        for i, fd in enumerate(sch.get('m_pFields') or []):
            o = ob(fd) or {}
            pid = self.f.eid(o.get('m_paramElemId'))
            x = {'heading': o.get('m_columnHeading') or '', 'width': o.get('m_columnWidth') or 0.08, 'param': pid, 'index': i,
                 'groups': list(o.get('m_headerIds') or []),
                 'pname': self.dec.param_names.get(str(pid)), 'source': o.get('m_sourceType'), 'total': o.get('m_displayType') == 1,
                 'align': (ob(o.get('m_oStyle')) or {}).get('m_horizontalAlignment') or 0,
                 'hstyle_align': (ob(o.get('m_oHeaderStyle')) or {}).get('m_horizontalAlignment')}
            all_fields.append(x)
            if not o.get('m_hidden'): fields.append(x)
        data = ob(fl.get('m_pData')) or {}
        secs = [ob(s) for s in data.get('m_SectionData') or []]
        def rowh(i, d):
            try: return ob(secs[i]['m_rows'][0]).get('m_dHeight') or d
            except Exception: return d
        def rowh_i(sec, i):
            try: return ob(sec['m_rows'][i]).get('m_dHeight')
            except Exception: return None
        segs = [ob(s) for s in fl.get('m_segmentRecords') or []]
        fids = [(ob(x) or {}).get('m_id') for x in sch.get('m_fieldIds') or []]
        # header section rows after the title row: merged note rows ('To learn more about ...' in the Commercial 'How Do I' schedule)
        hdr_rows = []; title_size = None
        sched_font = next((self.doc['fonts'].get(self.f.eid(x)) for x in fl.get('m_fontIds') or [] if self.doc['fonts'].get(self.f.eid(x))), None)
        try:
            sd0 = ob(secs[0])
            c00 = ob(ob(ob(sd0['m_tableCells'][0])['m_arrCells'][0]).get('m_oTableCellStyle')) or {}
            title_size = (cell_text_size(c00, sched_font) if c00.get('m_textSize') else None) if os.environ.get('RVT_TITLE_FONTSIZE_FLAG', '1') == '1' else ((c00.get('m_textSize') or 0) / 100 / 12 or None)      # same size-override flag as the header rows (S001 How Do I title 12.5 pt)
            for ri, tc in enumerate(sd0.get('m_tableCells') or []):
                if ri == 0: continue
                cells = [ob(c) for c in ob(tc).get('m_arrCells') or []]
                txt = next((str(c.get('m_text')) for c in cells if c.get('m_text')), '')
                if not txt: continue
                c = next(c for c in cells if c.get('m_text')); st = ob(c.get('m_oTableCellStyle')) or {}
                hdr_rows.append({'text': txt, 'size': cell_text_size(st, sched_font), 'font': st.get('m_fontName') or 'Arial',
                                 'halign': (ob(st.get('m_oHelper')) or {}).get('m_horAlignment') or 0, 'height': rowh_i(sd0, ri)})
        except Exception: hdr_rows = []
        for f_, a_ in zip(fields, heading_aligns(secs)): f_['head_align'] = a_
        apply_header_style(fields)
        return {'name': fl.get('m_viewName'), 'title': sch.get('m_altScheduleTitle') or fl.get('m_viewName'), 'fields': fields,
                'show_title': sch.get('m_showTitle', 1), 'show_headers': sch.get('m_showHeaders', 1), 'initial_spacer': sch.get('m_showInitialSpacer'),
                'grid_lines': sch.get('m_showGridLines', 1), 'outline': sch.get('m_showOutline', 1), 'fixed': sch.get('m_bFixedHeight'),
                'height': (segs[0].get('m_height') if segs else None), 'segments': [(float(g.get('m_height') or 0), [self.f.eid(x) for x in g.get('m_scheduleInstanceIds') or []]) for g in segs], 'title_h': rowh(0, 1 / 24), 'body_h': rowh(1, 1 / 72),
                'category': self.f.eid(sch.get('m_categoryId')), 'instance': sch.get('m_bInstanceSchedule', 1),
                'filters': [(path(x, 'm_fieldId', 'm_id'), (ob(x) or {}).get('m_filterType'), (ob((ob(x) or {}).get('m_value')) or {})) for x in sch.get('m_filterArr') or []],
                'sort': [(path(s, 'm_fieldId', 'm_id'), (ob(s) or {}).get('m_sortOrder', 0)) for s in sch.get('m_sortFieldArr') or []],
                'gflags': [int((ob(s) or {}).get('m_groupingFlags') or 0) for s in sch.get('m_sortFieldArr') or []],
                'grand': (sch.get('m_showGrandTotal'), sch.get('m_showGrandTotalTitle'), sch.get('m_showGrandTotalCount'), sch.get('m_grandTotalTitle') or 'Grand total'),
                'field_ids': fids, 'header_rows': hdr_rows, 'title_size': title_size, 'all_fields': all_fields, 'header_set': {h.get('m_id'): h.get('m_caption') or '' for h in (ob(x) for x in sch.get('m_headerSet') or []) if h},
                'fonts': {k: self.font(fl.get(k)) for k in ('m_titleTextTypeId', 'm_headerTextTypeId', 'm_bodyTextTypeId')},
                'grid_gs': self.sc.cat_gstyle(self.f.eid(sch.get('m_bodyGridCategoryId'))), 'outline_gs': self.sc.cat_gstyle(self.f.eid(sch.get('m_outlineGridCategoryId'))), 'medium_gs': self.sc.cat_gstyle(-2000043), 'ul_title': (sch.get('m_underlineTitle'), self.sc.cat_gstyle(self.f.eid(sch.get('m_titleUnderlineCategoryId')))), 'ul_head': (sch.get('m_underlineHeaders'), self.sc.cat_gstyle(self.f.eid(sch.get('m_columnHeaderUnderlineCategoryId')))), 'tb_inst': self.f.eid(sch.get('m_titleBlockInstId'))}

    def rev_rows(self, d, sheet_id):
        """revision schedule of a title block: one row per revision listed on the sheet (sheet m_explicitlyPresentRevisionIds, ascending sequence number): number, description, date, issued by / to"""
        if os.environ.get('RVT_REVROWS', '1') != '1' or sheet_id is None: return []
        try:
            r = self.f.rec(sheet_id)
            ids = [self.f.eid(x) for x in (r['fields'].get('m_explicitlyPresentRevisionIds') or [])]
            revs = [self.f.rec(i) for i in ids]; revs = [x for x in revs if x]
            revs.sort(key=lambda x: x['fields'].get('m_sequenceNumber') or 0)
            out = []
            for rv in revs:
                fl = rv['fields']
                vals = {'umber': str(fl.get('m_numberStr') or ''), 'escription': str(fl.get('m_description') or ''), 'ate': str(fl.get('m_date') or ''), 'ssued by': str(fl.get('m_issuedBy') or ''), 'ssued to': str(fl.get('m_issuedTo') or '')}
                row = []
                for f in d['fields']:
                    nm = str(f.get('pname') or f.get('heading') or '')
                    row.append(next((v for k, v in vals.items() if k in nm), ''))
                out.append(row)
            return out
        except Exception: return []

    def listed_sheet(self, sh):
        """Sheets schedules leave out the internal sheet a group type owns (m_unplacedOwnerId set, sheet 'Unnamed'; Snowdon HVAC M107):
        Revit's Sheet Index goes M106 -> M200 (RVT_SCHED_SHEETLIST=0 lists every sheet record)"""
        if os.environ.get('RVT_SCHED_SHEETLIST', '1') != '1': return True
        r = self.f.rec(sh.get('id'))
        o = (r or {'fields': {}})['fields'].get('m_unplacedOwnerId')
        return o is None or self.f.eid(o) in (None, INVALID)

    def rows(self, d, sheet_id=None):
        """element rows: elements of the category (instances unless a type schedule); revision schedules: revisions shown on the sheet (?)"""
        cat = d['category']; out = []
        if cat == -2003100:                                              # Sheets: one row per sheet (number, name, ...)
            sheets = sorted((sh for sh in self.doc['sheets'].values() if self.listed_sheet(sh)), key=lambda x: str(x.get('sheetNumber')))
            from .sheet import SHEET_FIELDS
            def cell(sh, fd):
                n = fd.get('pname') or fd['heading']
                if n in ('Sheet Number', 'Number'): return str(sh.get('sheetNumber') or '')
                if n in ('Sheet Name', 'Name'): return str(sh.get('name') or '')
                if fd.get('param') in SHEET_FIELDS:                   # built-in sheet parameters live in the sheet record (Drawn By, Checked By, Approved By, ...)
                    r = self.f.rec(sh.get('id'))
                    v = ((r or {'fields': {}})['fields'].get(SHEET_FIELDS[fd['param']]))
                    if v not in (None, ''): return str(v)
                return str((sh.get('params') or {}).get(n, ''))
            if not d.get('sort') or os.environ.get('RVT_SCHED_SHEETSORT', '1') != '1':
                return [[cell(sh, fd) for fd in d['fields']] for sh in sheets]
            # the schedule's own sort / group fields, the sheet number order underneath (2024 Snowdon Site G100 'Sheet Index' sorted by the
            # shared 'Sheet Sort' then grouped by 'Sheet Group': 'General' G001 G100, 'Architectural' A101; was flat number order A101 G001 G100)
            af = d.get('all_fields') or []; fi = d.get('field_ids') or []; out = []
            for sh in sheets:
                sid = sh.get('id'); p = (self.params().get(sid) or {}).get('params') or {}; sk = []
                for fid, order in d['sort']:
                    if fid in fi: fid = fi.index(fid)
                    fd = af[fid] if isinstance(fid, int) and 0 <= fid < len(af) else None
                    n = fd and (fd.get('pname') or fd.get('heading'))
                    v = cell(sh, fd) if n in ('Sheet Number', 'Number', 'Sheet Name', 'Name') else (self.value(sid, fd, p) if fd else None)
                    k = (0, float(v), '') if isinstance(v, (int, float)) and not isinstance(v, bool) else (1, 0.0, str(v or ''))
                    sk.append((k, order))
                out.append((sid, sk, [cell(sh, fd) for fd in d['fields']]))
            for i in reversed(range(len(d['sort']))):
                out.sort(key=lambda r: r[1][i][0], reverse=bool(out and out[0][1][i][1]))
            return group_rows(out, d, len(d['fields']))
        for eid, e in self.sc_vis_info().items():
            if e['cat'] != cat or (e['owner'] not in (INVALID,) and cat != ANNOTATION_SYMBOLS): continue      # generic annotations (help icons) are view-owned but still listed
            if bool(e['type']) == bool(d['instance']): continue
            p = (self.params().get(eid) or {}).get('params') or {}
            sk = []
            for fid, order in d.get('sort') or []:
                af = (d.get('all_fields') or []); fi = d.get('field_ids') or []
                if fid in fi: fid = fi.index(fid)                       # sort fields name a field id (m_fieldIds order = field order), not an index
                if isinstance(fid, int) and 0 <= fid < len(af):
                    v = self.value(eid, af[fid], p)
                    lvl_ = None
                    if isinstance(v, int) and not isinstance(v, bool) and os.environ.get('RVT_SCHED_IDSORT', '1') == '1':
                        disp_ = self.cell_text(eid, af[fid], p)
                        pl_ = self.params().get(v) or {}
                        if pl_.get('class') == 'Level' and isinstance((pl_.get('params') or {}).get('Elevation'), (int, float)):
                            lvl_ = (0, float(pl_['params']['Elevation']), disp_ or str(v))      # Levels sort by elevation, then name (Snowdon M002: Parking first, L1 - Block 35/37/43, .. R2)
                        elif disp_ and disp_ != str(v): v = disp_      # other element ids sort by their displayed name
                    elif isinstance(v, str) and (af[fid].get('pname') == 'Level' or 'Level' in (af[fid].get('heading') or '')) and os.environ.get('RVT_SCHED_IDSORT', '1') == '1':
                        el_ = self.level_elevations().get(v)
                        if el_ is not None: lvl_ = (0, el_, v)      # spaces / rooms give their Level as its name: same elevation order (Snowdon HVAC M002 Space Schedule: Parking group first)
                    k = lvl_ or ((0, float(v), '') if isinstance(v, (int, float)) and not isinstance(v, bool) else (1, 0.0, str(v or '')))
                    sk.append((k, order))
            if d.get('filters') and os.environ.get('RVT_SCHED_FILTER', '1') == '1' and not self._passes(eid, d, p): continue
            out.append((eid, sk, [self.cell_text(eid, fd, p) for fd in d['fields']]))
        # schedule sort fields (m_sortFieldArr: field index incl. hidden fields, m_sortOrder 1 = descending), then element order
        out.sort(key=lambda r: r[0])
        for i in reversed(range(max((len(r[1]) for r in out), default=0))):
            out.sort(key=lambda r: r[1][i][0] if i < len(r[1]) else (2, 0.0, ''), reverse=bool(out and i < len(out[0][1]) and out[0][1][i][1]))
        d['zero'] = {i: self.fmt(0.0, fd.get('pname') or fd.get('heading') or '') for i, fd in enumerate(d['fields']) if fd.get('total')}
        return group_rows(out, d, len(d['fields']))

    def level_elevations(self):
        """Level name -> elevation (memoised)"""
        m = self.__dict__.get('_lvl_el')
        if m is None:
            m = {}
            for x in self.params().values():
                q = x.get('params') or {}
                if x.get('class') == 'Level' and isinstance(q.get('Elevation'), (int, float)):
                    nm = q.get('Name') if isinstance(q.get('Name'), str) else None
                    if nm: m[nm] = float(q['Elevation'])
            self._lvl_el = m
        return m

    def _passes(self, eid, d, p):
        """schedule filters (m_filterArr: field id, internal type = API ScheduleFilterType + 2: 3 not equal, 9 does not contain, ...; value m_str / m_dbl); all must hold.
        Commercial 'How Do I' (type 3, ''): the row without a topic is not listed (Revit's table is one row shorter)"""
        fi = d.get('field_ids') or []; af = d.get('all_fields') or []
        for fid, typ, val in d['filters']:
            if fid in fi: k = fi.index(fid)
            else: k = fid if isinstance(fid, int) else -1
            if not (0 <= k < len(af)): continue
            raw = self.value(eid, af[k], p); txt = str(self.cell_text(eid, af[k], p) or '')
            sv = str(((val.get('m_str') or {}) if isinstance(val.get('m_str'), dict) else {'m_str': val.get('m_str')}).get('m_str') or '')
            a, b = txt.lower(), sv.lower()
            if getattr(raw, 'raw', None) is not None: raw = raw.raw          # calculated cell text with its number (elecload.Num: Current Rating 1200 A)
            num = isinstance(raw, (int, float)) and not isinstance(raw, bool); dv = val.get('m_dbl') or 0.0
            ok = {2: a == b, 3: a != b, 8: b in a, 9: b not in a, 10: a.startswith(b), 11: not a.startswith(b), 12: a.endswith(b), 13: not a.endswith(b)}.get(typ)
            if typ in (4, 5, 6, 7) and num: ok = {4: raw > dv, 5: raw >= dv, 6: raw < dv, 7: raw <= dv}[typ]
            if ok is None: continue
            if not ok: return False
        return True

    def cell_text(self, eid, fd, named):
        v = self.value(eid, fd, named)
        if v is None and fd['heading'].rstrip().endswith('?') and fd['param'] in self._raw(eid): v = False       # a Yes/No parameter stored as 0
        if v is None and fd['heading'].rstrip().endswith('?') and self._raw_has(eid, fd['param']): v = False
        if v is None and fd['param'] == ROOM_AREA and os.environ.get('RVT_SCHED_NOTENCLOSED', '1') == '1' and (self.f.rec(eid) or {}).get('class') == 'RoomElem':
            return 'Not Enclosed'          # a room / space without a computed area (Revit 2024 PDF Snowdon HVAC M002 Space Schedule: every space 'Not Enclosed')
        return self.fmt(v, fd['pname'])

    def _raw_has(self, eid, pid):
        r = self.f.rec(eid)
        return any(self.f.eid(e.get('m_paramId')) == pid for e in (ob((r or {'fields': {}})['fields'].get('m_pInstParams')) or {}).get('m_params') or [])

    def value(self, eid, fd, named):
        """cell value by parameter id: the element's stored values, then its type's (derived symbols -> master type, family type
        parameters by caption through rvt_params.symbol_params), then the reader's named parameters"""
        pid = fd['param']
        if pid == -1153537:
            from .elecload import node_name
            nn = node_name(self.f, eid)
            if nn: return nn
        raw = self._raw(eid)
        if pid in raw and raw[pid] not in (None, ''): return raw[pid]
        tp = self._type_params(eid)
        if pid in tp and tp[pid] not in (None, ''): return tp[pid]
        v = named.get(fd['pname'])
        if v is None and fd['pname'] in tp: v = tp[fd['pname']]
        if v is None and pid == ABL_TYPE_PARAM:
            from .filters import area_based_load_type
            v = area_based_load_type(self.f, eid)
        if v is None:
            from .elecload import CALC_PARAMS, load_values
            if pid in CALC_PARAMS: v = load_values(self.f, eid).get(pid)      # area based electrical loads: calculated, not stored (Snowdon E010)
        if v is None and pid == -1001362:                            # Head Height (not stored): sill elevation + type height
            r = self.f.rec(eid); h = tp.get(-1001300)
            el = (r or {'fields': {}})['fields'].get('m_elevation')
            if isinstance(h, (int, float)) and isinstance(el, (int, float)): v = float(el) + float(h)
        if pid in (-1001300, -1001301) and (v is None or v == 0) and os.environ.get('RVT_SCHED_BBOXHW', '1') == '1':      # door / window size not stored (curtain-wall doors: size follows the panel): the family symbol's tight box (Commercial A-04 doors 101A-D: 8' - 0" x 2' - 10 3/4")
            try:
                ii = ob((self.f.rec(eid) or {'fields': {}})['fields'].get('m_pInstanceInfo')) or {}
                sym = self.f.eid(ii.get('m_symbolId')); tb = (self.f.g.res.get(sym) or {}).get('tight')
                if tb: v = float(tb[1][2] - tb[0][2]) if pid == -1001300 else float(tb[1][0] - tb[0][0])
            except Exception: pass
        return v

    def _raw(self, eid):
        out = {}
        r = self.f.rec(eid)
        for e in (ob((r or {'fields': {}})['fields'].get('m_pInstParams')) or {}).get('m_params') or []:        # annotation symbols keep their instance values here
            pid = self.f.eid(e.get('m_paramId'))
            if isinstance(pid, int) and pid not in out:
                out[pid] = e['m_str'] if e.get('m_str') else (e.get('m_int') if e.get('m_int') else (e.get('m_value') or None))
        for k in ('m_pParamValueSetAString', 'm_pParamValueSetDouble', 'm_pParamValueSetInt', 'm_pParamValueSetElementId'):
            for e in (ob((r or {'fields': {}})['fields'].get(k)) or {}).get('m_paramSet') or []:
                pid = e.get('m_paramId')
                if isinstance(pid, int): out[pid - 2 ** 32 if pid >= 2 ** 31 else pid] = e.get('m_value')
        return out

    def _type_params(self, eid):
        r = self.f.rec(eid)
        ii = ob((r or {'fields': {}})['fields'].get('m_pInstanceInfo')) or {}
        sym = self.f.eid(ii.get('m_symbolId')) if ii else None
        if sym in (None, INVALID): return {}
        c = self.__dict__.setdefault('_tp', {})
        if sym not in c:
            try:
                import rvt_params
                c[sym] = dict(rvt_params.symbol_params(self.f.fn, sym))
            except Exception: c[sym] = {}
            # built-in type values kept in the (master) symbol's m_pParams under unsigned built-in ids (window Width -1001301 = 2.5,
            # Height -1001300 = 4.0 on 2020 Residential type 159300); not in symbol_params yet (NEEDS-FROM-READER.md item 3)
            chain = [sym]
            while len(chain) < 4:
                rr = self.f.rec(chain[-1]); m = self.f.eid((rr or {'fields': {}})['fields'].get('m_masterId'))
                if m in (None, INVALID) or m in chain: break
                chain.append(m)
            for t in chain:
                rr = self.f.rec(t)
                for e in (ob((rr or {'fields': {}})['fields'].get('m_pParams')) or {}).get('m_params') or []:
                    pid = e.get('m_paramId')
                    if not isinstance(pid, int) or pid < 2 ** 31: continue
                    pid -= 2 ** 32
                    v = e['m_str'] if e.get('m_str') else (e.get('m_value') if e.get('m_value') else e.get('m_int'))
                    c[sym].setdefault(pid, v)
        return c[sym]

    def sc_vis_info(self):
        if not hasattr(self, '_info'):
            from .visibility import ElementInfo
            self._info = ElementInfo(self.dec).info
        return self._info

    LENGTHS = ('Length', 'Offset', 'Width', 'Height', 'Elevation', 'Thickness', 'Depth', 'Perimeter', 'Diameter', 'Radius', 'Size')

    def fmt(self, v, pname=''):
        """schedule cell text: element ids -> element / type / family names, lengths in project units"""
        from . import units
        if v is None: return ''
        if isinstance(v, str) and hasattr(v, 'raw'): return v          # preformatted calculated value carrying its raw number (elecload.Num)
        pname = pname or ''
        if isinstance(v, bool): return 'Yes' if v else 'No'
        if isinstance(v, int) and not isinstance(v, bool) and (abs(v) > 1000 or v == -1) and pname not in ('Count',):
            if v == -1: return ''
            return self.name_of(v, pname)
        if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= 1000 and 'Level' in pname and os.environ.get('RVT_SCHED_LOWID', '1') == '1' \
                and (self.params().get(v) or {}).get('class') == 'Level':
            return self.name_of(v, pname)          # a low element id naming a Level (Snowdon HVAC 2024 M002 HRU109A: m_assocLevelId 30 = 'L1 - Block 43', not '30')
        if isinstance(v, float):
            if any(w in pname for w in self.LENGTHS): return units.fmt_length(v, {'m_bUseDefault': 1}, units.length_format(self.f))
            if 'Area' in pname: return ('%.2f m²' % (v * 0.09290304)) if not units.is_imperial(self.f) else '%d SF' % round(v)
            if 'Volume' in pname: return ('%.2f m³' % (v * 0.028316846592)) if not units.is_imperial(self.f) else '%.2f CF' % v
            return '%g' % v
        return str(v)

    def name_of(self, eid, pname=''):
        r = self.f.rec(eid)
        if not r: return str(eid)
        fl = r['fields']
        if pname == 'Family' and 'm_familyId' in fl:
            fam = self.f.rec(self.f.eid(fl['m_familyId']))
            if fam and fam['fields'].get('m_name'): return fam['fields']['m_name']
        if pname == 'Family and Type' and 'm_familyId' in fl:
            fam = self.f.rec(self.f.eid(fl['m_familyId']))
            return '%s: %s' % ((fam or {'fields': {}})['fields'].get('m_name', ''), (ob(fl.get('m_symbolInfo')) or {}).get('m_name', ''))
        for k in ('m_symbolInfo', 'm_name', 'm_viewName', 'm_text'):
            v = fl.get(k)
            if isinstance(v, dict): v = (ob(v) or {}).get('m_name')
            if isinstance(v, str) and v: return v
        return str(eid)

    def prims(self, sched_id, origin, sheet_id=None, inst_id=None):
        d = self.definition(sched_id)
        if not d or not d['fields']: return []
        x0, y0 = origin[0], origin[1]
        W = sum(f['width'] for f in d['fields'])
        rows = self.rev_rows(d, sheet_id) if d['tb_inst'] not in (None, INVALID) else self.rows(d, sheet_id)       # title block revision schedules: the revisions present on the sheet
        out = []; y = y0
        def line(a, b, heavy=False):
            if d.get('grid_lines') == 0: return
            if heavy in ('ut', 'uh'):
                # title / heading underlines: the schedule's own underline flag and style (m_underlineTitle / m_underlineHeaders with their category);
                # not underlined = the body grid style (Revit 2024 PDFs, Snowdon Sheet Index: 0.24 pt; we drew Medium Lines 0.58 pt). RVT_SCHED_UL=0: Medium Lines
                if os.environ.get('RVT_SCHED_UL', '1') == '1':
                    on_, ugs = d.get('ul_title' if heavy == 'ut' else 'ul_head') or (0, None)
                    out.append({'t': 'line', 'pts': [[a[0], a[1], 0], [b[0], b[1], 0]], 'gs': ugs if on_ and ugs is not None else d['grid_gs'], 'cond': [], 'elem': sched_id, 'w_min': 0.0})
                    return
                heavy = 'mid'
            gs_ = d['medium_gs'] if heavy == 'mid' and d.get('outline') and d.get('medium_gs') is not None and os.environ.get('RVT_SCHED_OUTLINE', '1') == '1' else d['outline_gs'] if heavy and d.get('outline') and d.get('outline_gs') is not None and os.environ.get('RVT_SCHED_OUTLINE', '1') == '1' else d['grid_gs']
            out.append({'t': 'line', 'pts': [[a[0], a[1], 0], [b[0], b[1], 0]], 'gs': gs_, 'cond': [], 'elem': sched_id, 'w_min': 0.457 if heavy is True and os.environ.get('RVT_SCHED_LW', '1') == '1' and (d.get('outline') or os.environ.get('RVT_SCHED_OLGAP', '1') != '1') else 0.0})      # Revit PDFs (pt widths): schedule outline 1.3 pt = 0.457 mm (Commercial Door Schedule verticals, Snowdon Sheet Index), inner grid 0.24 pt = 0.085 mm black
        def text(s, x, yy, w, h, font, halign=1, title=False, band=None):
            size, name, bold = font
            pad = PAD_EM * size if PAD_EM else (LEFT_PAD if size < BIG_TEXT else LEFT_PAD_BIG)
            em_ = size * self.em_k(d)
            y_ = yy - h / 2
            if not title and d.get('grid_lines', 1) != 0 and os.environ.get('RVT_SCHED_BASE', '1') == '1':
                # a cell's text line sits on a baseline CELL_BASE em above the bottom of its band, whatever the font (Revit 2024 PDFs: Arial 9 pt rows
                # 4.65 pt = 0.372 em, Trebuchet headings 0.376 em at 9 and 13.5 pt); centring by the font's metrics put Arial 0.25 pt low, Trebuchet 0.3-0.4 pt high
                try: from .svg import BASE_OFF
                except ImportError: BASE_OFF = {'trebuchet': (0, 0.335, 0), 'arial': (0, 0.338, 0)}      # svg's middle-anchor offsets (unit tests stub svg)
                y_ = yy - h + (CELL_BASE + BASE_OFF['trebuchet' if 'trebuchet' in (name or '').lower() else 'arial'][1]) * em_
                # band: a one-line band centred in a taller row (Revit 2024 PDF Snowdon E010: 'Grand total:' midway between the two lines of its
                # wrapped '1033304 / VA' total, 7 pt above the bottom line; RVT_SCHED_GRANDMID=0: on the bottom line)
                if band is not None and h > band and os.environ.get('RVT_SCHED_GRANDMID', '1') == '1': y_ += (h - band) / 2
            size *= 0.72 * self.em_k(d)
            out.append({'t': 'text', 'text': s, 'origin': [x + (w / 2 if halign == 1 else w - pad if halign == 2 else pad), y_, 0], 'x': [1, 0, 0], 'size': size, 'font': name, 'bold': bold,
                        'halign': halign, 'valign': 1, 'anchor': True, 'cond': [], 'gs': None, 'elem': sched_id})
        if d['show_title']:
            h = d['title_h']
            if d.get('title_size') and d.get('header_rows'): text(d['title'], x0, y, W, h, (d['title_size'] / (0.72 * self.em_k(d)), 'Arial', 0), title=True)   # explicit cell text size (a schedule with a styled header section) is drawn at size / 0.72
            else: text(d['title'], x0, y, W, h, d['fonts']['m_titleTextTypeId'], title=True)
            if d.get('grid_lines', 1) and os.environ.get('RVT_SCHED_FIT', '1') == '1':          # the title row is boxed by the grid (Revit Window Schedule export: lines at the title's top, left and right edges)
                line((x0, y), (x0 + W, y), True); line((x0, y), (x0, y - h), True); line((x0 + W, y), (x0 + W, y - h), True); line((x0, y - h), (x0 + W, y - h), 'ut')
            y -= h
        from .viewdraw import wrap_text
        for hr in d.get('header_rows') or []:                                # merged note rows under the title (clipped to the row height with '...' like Revit)
            em = hr['size'] / 0.72; pitch = em * LINE_K; hh = hr['height'] or pitch
            if os.environ.get('RVT_SCHED_HDRPITCH', '1') == '1':          # wrapped header-row lines at the font's win height (Arial 1.117 em: Commercial cover 17.2 pt at 15.5, rst_basic S001 14.1 at 12.5; 1.15 drifted 0.3 pt a line)
                fn_ = (hr.get('font') or 'arial').lower(); pitch = em * (WIN_EM['arial black'] if 'black' in fn_ else next((v for k_, v in WIN_EM.items() if k_ in fn_), LINE_K)); hh = hr['height'] or pitch
            lines = wrap_text(hr['text'], W - float(os.environ.get('RVT_SCHED_HDRINSET', '0.0178')), em, hr['font']).split('\n')
            maxl = max(1, int(hh / pitch + 0.05))
            if len(lines) > maxl:
                lines = lines[:maxl]; lines[-1] = lines[-1].rstrip() + '...'
            out.append({'t': 'text', 'text': '\n'.join(lines), 'origin': [x0 + LEFT_PAD_H, y - max(0.0, (hh - len(lines) * pitch) / 2) - 0.0005, 0], 'x': [1, 0, 0], 'size': hr['size'],
                        'font': hr['font'], 'bold': False, 'halign': 0, 'valign': 0, 'anchor': True, 'cond': [], 'gs': None, 'elem': sched_id})
            if d.get('grid_lines', 1) and os.environ.get('RVT_SCHED_FIT', '1') == '1':
                line((x0, y - hh), (x0 + W, y - hh)); line((x0, y), (x0, y - hh)); line((x0 + W, y), (x0 + W, y - hh))
            y -= hh
        hb = d['body_h'] or d['fonts']['m_bodyTextTypeId'][0] * 2.2
        if d.get('grid_lines') == 0: hb = max(hb, d['fonts']['m_bodyTextTypeId'][0] * (1.917 if os.environ.get('RVT_SCHED_GL', '1') == '1' else 1.2 * 0.72 * 1.8))   # gridless lists: rows follow the larger text
        elif os.environ.get('RVT_SCHED_FIT', '1') == '1': hb = max(hb, d['fonts']['m_bodyTextTypeId'][0] * (row_pitch(d['fonts']['m_bodyTextTypeId'][1]) if (self.old_em(d) or os.environ.get('RVT_SCHED_P', 'new') == 'new') else 1.597 * self.em_k(d)))      # Door Schedule PDF: body pitch 4.565 mm = 1.917 x 3/32in, header rows 6.09 mm = 1.917 x 1/8in, Sheet List 12.17 mm = 1.917 x 1/4in   # Revit's rows follow the text (2020 Window Schedule export: pitch 0.0199 ft vs stored 0.0139)
        hh = hb
        if d.get('grid_lines') == 0 and d['show_headers'] and os.environ.get('RVT_SCHED_GLHDR', '1') == '1':
            # a gridless heading row follows its own (larger) text like gridless rows follow theirs: 2022 / 2023 rst_advanced S-3.0 title block
            # revision schedule, headings 3/16in over 1/8in rows: Revit PDF baseline 20.0 pt under the schedule top (row 1.917 x 13.5 pt), the body
            # row height put it at 16.0. RVT_SCHED_GLHDR=0: heading row = body row (old)
            hs_ = d['fonts']['m_headerTextTypeId'][0] or 0.0
            hh = max(hb, hs_ * (1.917 if os.environ.get('RVT_SCHED_GL', '1') == '1' else 1.2 * 0.72 * 1.8))
        if d.get('grid_lines') != 0 and os.environ.get('RVT_SCHED_FIT', '1') == '1' and os.environ.get('RVT_SCHED_HDR', '1') == '1':
            bs_, hs_ = d['fonts']['m_bodyTextTypeId'][0], d['fonts']['m_headerTextTypeId'][0]
            if bs_ and hs_ and hs_ > bs_: hh = hb * hs_ / bs_      # heading rows follow the (larger) heading text like the body rows follow theirs (Commercial Door Schedule PDF: 2 x 6.09 mm heading rows vs 4.57 mm body rows)
            if os.environ.get('RVT_SCHED_ROWFONT', '1') == '1':          # and the heading font's own row pitch (Snowdon 2024 Sheet Index: Trebuchet headings over Arial rows, heading row 34.15 pt = 9 x 2.0474 + one wrapped line; was 33.0, every row below 1.15 pt high)
                hh *= row_pitch(d['fonts']['m_headerTextTypeId'][1]) / row_pitch(d['fonts']['m_bodyTextTypeId'][1])
        if d.get('grid_lines') == 0 and not d['show_headers'] and d['show_title'] and os.environ.get('RVT_SCHED_GL', '1') == '1': y -= hb      # hidden heading row keeps its height (Commercial Sheet List PDF: first row 2 pitches below the title)
        top_grid = y
        inner = set()                                    # x of column boundaries inside a header group (no line through the group row)
        if d['show_headers'] and any(f.get('groups') for f in d['fields']):
            # grouped headings (m_headerSet, field m_headerIds): group captions over their columns, other headings span both rows
            h = hh; x = x0; hf = d['fonts']['m_headerTextTypeId']; i = 0; fs = d['fields']
            line((x0, y), (x0 + W, y), 'ut')
            while i < len(fs):
                g = fs[i]['groups'][0] if fs[i].get('groups') else None
                if g is None:
                    hd = fs[i]['heading']; fit = os.environ.get('RVT_SCHED_FIT', '1') == '1'
                    est = len(hd) * 0.55 * hf[0] * self.em_k(d)                        # Arial average advance ~0.5 em
                    if fit and ' ' in hd and est > fs[i]['width'] - 0.004:            # a heading wider than its column wraps: two lines, one per heading row (Revit: 'Head' / 'Height')
                        a_, b_ = hd.split(' ', 1) if hd.count(' ') == 1 else (hd[:hd.rfind(' ')], hd[hd.rfind(' ') + 1:])
                        text(a_, x, y, fs[i]['width'], h, hf); text(b_, x, y - h, fs[i]['width'], h, hf)
                    else: text(hd, x, (y - h) if fit else (y - h / 2), fs[i]['width'], h, hf)                       # a single line sits in the lower heading row (Revit 'Type Mark')
                    x += fs[i]['width']; i += 1; continue
                j = i; gw = 0.0
                while j < len(fs) and (fs[j]['groups'][:1] == [g]): gw += fs[j]['width']; j += 1
                text(d['header_set'].get(g, ''), x, y, gw, h, hf)
                line((x, y - h), (x + gw, y - h))
                xx = x
                for f in fs[i:j]:
                    text(f['heading'], xx, y - h, f['width'], h, hf); xx += f['width']
                    if xx < x + gw - 1e-9: inner.add(round(xx, 9))
                x += gw; i = j
            y -= 2 * h; line((x0, y), (x0 + W, y), 'uh'); header_top = y + 2 * h
        elif d['show_headers']:
            h = hh; x = x0; hf = d['fonts']['m_headerTextTypeId']; wrap = os.environ.get('RVT_SCHED_WRAP', '1') == '1'
            lp = hf[0] * self.em_k(d) * heading_pitch(hf[1] if len(hf) > 1 else 'Arial') if wrap else 0.0          # headings wider than their column wrap at the space (Snowdon Sheet Index PDF: 'Sheet' / 'Number'); the row grows by a text line and the lines sit at its bottom
            def lines_of(f):
                hd = f['heading']
                hw_ = lambda t_: heading_wider(t_, f['width'], hf[0] * self.em_k(d), hf[1] if len(hf) > 1 else 'Arial', bool(hf[2]) if len(hf) > 2 else False)
                if wrap and ' ' in hd and hw_(hd) and os.environ.get('RVT_SCHED_HDR_GREEDY', '1') == '1':
                    # greedy word wrap: as many words per line as fit the column (Revit 2024 PDF Snowdon E010 meter bank: 'Total' / 'Connected' / 'Current')
                    return wrap_words(hd, hw_)
                if wrap and ' ' in hd and heading_wider(hd, f['width'], hf[0] * self.em_k(d), hf[1] if len(hf) > 1 else 'Arial', bool(hf[2]) if len(hf) > 2 else False): return hd.split(' ', 1) if hd.count(' ') == 1 else [hd[:hd.rfind(' ')], hd[hd.rfind(' ') + 1:]]
                cb = char_break(hd, f['width'], hf[0] * self.em_k(d), hf[1] if len(hf) > 1 else 'Arial', bool(hf[2]) if len(hf) > 2 else False) if wrap else None
                return cb or [hd]
            # the row grows by the cell line height lr per wrapped line while the glyph lines keep the text pitch lp from the top of their (bottom-aligned)
            # block (Revit 2024 PDF Snowdon E010, Arial 9 pt: heading rows 31.80 / 46.35 pt for 2 / 3 lines = 17.25 + n x 14.55, text pitch 14.05;
            # we grew by 14.05 and every row below sat 0.5 / 1.0 pt high). Trebuchet: no evidence of a difference (Sheet Index 15.72 vs 15.75)
            lr = hf[0] * self.em_k(d) * heading_row_growth(hf[1] if len(hf) > 1 else 'Arial') if wrap else 0.0
            nl = max(len(lines_of(f)) for f in d['fields']); extra = (nl - 1) * lr; h = hh + extra
            for f in d['fields']:
                ls = lines_of(f)
                for i, t_ in enumerate(ls): text(t_, x, y - extra + (len(ls) - 1) * lr - i * lp, f['width'], hh, hf, halign=f.get('head_align', 1))
                x += f['width']
            line((x0, y), (x0 + W, y), 'ut'); y -= h; line((x0, y), (x0 + W, y), 'uh')
        gap = None
        if d['show_headers'] and d.get('grid_lines', 1) and d.get('initial_spacer') and os.environ.get('RVT_SCHED_FIT', '1') == '1':
            gap = y; y -= hb; line((x0, y), (x0 + W, y))                  # 'blank row before data': one body-height row without grid between the headings and the first row (Revit Window Schedule export)
        # a segment's m_height holds its headings and rows, not the title (Revit 2024 PDF Snowdon E010 meter bank: 17 rows in the 0.396 ft segment)
        head_ = (y0 - y) - (d['title_h'] if d['show_title'] and os.environ.get('RVT_SCHED_SEG_NOTITLE', '1') == '1' else 0.0)
        seg_h = split_segment(d.get('segments'), inst_id, head_, hb)
        if seg_h is not None and os.environ.get('RVT_SCHED_SPLIT', '1') == '1':
            (a_, b_), h_ = seg_h; rows = rows[a_:b_]
            if d['fixed']: d = dict(d, height=h_)
        n = len(rows)
        if d['fixed'] and d['height']:
            n = max(n, int((d['height'] - (y0 - y)) / hb + 1e-6))
        bsize, bname, bbold = d['fonts']['m_bodyTextTypeId']; bem = bsize * self.em_k(d)
        # Revit draws no grid through group header / footer / blank rows and the grand total: each group's rows form their own gridded
        # block (Revit 2024 PDF Snowdon E010 load schedule: 'Commercial Tenant' header, '332664 VA' footer and the blank line are bare text)
        # (also below a blank spacer row: Revit 2024 PDF Snowdon HVAC Space Schedule, footer 'Parking: 6' bare under the spacer; RVT_SCHED_GAPBREAK=0: old)
        breaks_ = (gap is None or os.environ.get('RVT_SCHED_GAPBREAK', '1') == '1') and os.environ.get('RVT_SCHED_ROWGRID', '1') == '1'
        bare = lambda j: j < len(rows) and isinstance(rows[j], Row)
        spans_ = []
        for i in range(n):
            rh = hb
            if i < len(rows):
                x = x0
                if isinstance(rows[i], Row):                                # group footer / grand total: the title runs across the columns; a total wraps in its column
                    cells = list(rows[i])
                    if getattr(rows[i], 'kind', None) == 'grand' and os.environ.get('RVT_SCHED_GRANDSUM', '1') == '1':
                        cells = [c if k == 0 or not c else wrap_text(c, f['width'] - 0.008, bem, bname, bool(bbold)) for k, (f, c) in enumerate(zip(d['fields'], cells))]
                else: cells = [v if (isinstance(v, str) and re.fullmatch(r"[0-9 '\"/.-]+", v)) else wrap_text(v, f['width'] - 0.008, bem, bname, bool(bbold)) for f, v in zip(d['fields'], rows[i])]      # lengths and numbers never wrap: Revit lets them run into the next column
                nl = max((c.count('\n') + 1 for c in cells), default=1)
                if nl > 1: rh = hb + (nl - 1) * bem * LINE_K                      # a long value wraps inside its column and the row grows (Revit 'How Do I': two-line rows)
                for f, v, c in zip(d['fields'], rows[i], cells):
                    if nl > 1 and c and not (getattr(rows[i], 'kind', None) == 'grand' and '\n' not in c):
                        out.append({'t': 'text', 'text': c, 'origin': [x + LEFT_PAD_B, y - (hb - bem) / 2 - 0.0005, 0], 'x': [1, 0, 0], 'size': bsize * 0.72 * self.em_k(d), 'font': bname,
                                    'bold': bbold, 'halign': 0, 'valign': 0, 'anchor': True, 'cond': [], 'gs': None, 'elem': sched_id})
                    else:
                        # the field's own alignment (m_oStyle.m_horizontalAlignment 0 left, 1 centre, 2 right: Snowdon E010 bus schedule Voltage right,
                        # phases centred); a footer / header row's title in the first column runs from the left
                        al_ = (f.get('align') or 0) if os.environ.get('RVT_SCHED_ALIGN', '1') == '1' and not (isinstance(rows[i], Row) and f is d['fields'][0]) else 0
                        text(c, x, y, f['width'], rh if getattr(rows[i], 'kind', None) == 'grand' else hb, d['fonts']['m_bodyTextTypeId'], halign=al_, band=hb)      # a two-line grand total row centres its title (E010)
                    x += f['width']
            spans_.append((y, y - rh, bare(i)))
            y -= rh
            if not breaks_ or not bare(i) or (i + 1 < n and not bare(i + 1)): line((x0, y), (x0 + W, y))
        # the blank row before the data has no column lines; only the outline (when shown) runs through it, and an outline that is not shown
        # gets no heavy minimum width (Revit 2024 PDFs: Snowdon Sheet Index outline on, HVAC Space Schedule outline off: all 0.24 pt). RVT_SCHED_OLGAP=0: old
        x = x0
        for f in d['fields'] + [None]:
            # inside a header group the column line starts below the group caption
            hv = f is None or x == x0
            if gap is None and breaks_ and any(b_ for _, _, b_ in spans_):
                for ya, yb in grid_runs(spans_, top_grid - (hh if round(x, 9) in inner else 0)): line((x, ya), (x, yb), hv)
            elif gap is None: line((x, top_grid - (hh if round(x, 9) in inner else 0)), (x, y), hv)
            else:
                line((x, top_grid - (hh if round(x, 9) in inner else 0)), (x, gap), hv); (line((x, gap), (x, gap - hb), hv) if (hv and d.get('outline')) or os.environ.get('RVT_SCHED_OLGAP', '1') != '1' else None)
                if breaks_ and any(b_ for _, _, b_ in spans_):
                    for ya, yb in grid_runs(spans_, gap - hb): line((x, ya), (x, yb), hv)
                else: line((x, gap - hb), (x, y), hv)
            if f: x += f['width']
        return out
