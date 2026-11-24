"""Panel schedules on sheets (step 1: table grid, static texts, header parameter values; circuit rows are empty for now).
PanelScheduleSheetInstance (m_scheduleId, m_origin = table top-left in sheet feet, m_segments[].m_numberOfCircuitRows) ->
PanelScheduleView.m_oTableData.m_SectionData[4] (header, body, summary, footer), each with m_rows[].m_dHeight / m_cols[].m_dWidth (feet; row 0 and
column 0 are zero-size dummies), a section style and m_tableCells[row].m_arrCells[col]: static cells carry m_text, parameter cells (m_cellType 2)
m_paramId on the panel (PanelScheduleView.m_targetId). Text sizes are points (m_textSize 9 prints at 12.5 pt = 9 / 0.72, like other text).
Measured on Revit 2024 PDF of Snowdon Electrical E301: origin -> 'Branch Panel:' row top within 0.2 pt (x 913.6 pt, y 1401.5 / 752.0 pt)."""
import os, json
from .reader import ob, INVALID

PT_FT = 1 / 72.0 / 12.0
HALIGN = {0: 0, 1: 1, 2: 2}       # TableCellStyle m_horizontalAlignment: 0 left, 1 centre ('CKT', 'Circuit Description'), 2 right ('Location:'), Revit 2024 PDF E301
VALIGN = {0: 0, 4: 1, 8: 2}       # m_verticalAlignment: 0 top ('Notes:'), 4 middle, 8 bottom (body heading row: text on the row's bottom)
AMP_PARAMS = {'Mains', 'MCB Rating'}      # printed with the current unit ('200 A', '225 A' in Revit's PDF)
SIZE_K = 19.0 / 18.0               # printed size = m_textSize x 19/18 (9 -> 9.5 pt, 18 -> 19 pt in Revit's PDF)


def _u(o): return ob(o) if isinstance(o, dict) and 'obj' in o else o


_PN = None
def _param_names():
    global _PN
    if _PN is None:
        try: _PN = {int(k): v for k, v in json.load(open(os.path.join(os.environ.get('RVT_READER_DIR', os.path.expanduser('~/rvt-research')), 'param_names.json'))).items()}
        except Exception: _PN = {}
    return _PN


def _fmt(v):
    if isinstance(v, float): return ('%.0f' % v) if abs(v - round(v)) < 1e-9 else ('%g' % v)
    return '' if v is None else str(v)


def prims(f, inst_id, params=None):
    """sheet prims (feet) of one PanelScheduleSheetInstance"""
    ir = f.rec(inst_id)
    if not ir: return []
    fl = ir['fields']; view = f.rec(f.eid(fl.get('m_scheduleId')))
    if not view: return []
    vf = view['fields']; td = _u(vf.get('m_oTableData')) or {}
    org = (_u(fl.get('m_origin')) or {}).get('m_xyz') or [0, 0, 0]
    segs = [_u(s) for s in fl.get('m_segments') or []]
    ncirc = sum(int(s.get('m_numberOfCircuitRows') or 0) for s in segs) or None
    tgt = f.eid(vf.get('m_targetId'))
    pv = ((params or {}).get(tgt) or {}).get('params') or {}
    names = _param_names()
    out = []; x0, y = float(org[0]), float(org[1])
    line = {'w': 0.085, 'rgb': [0, 0, 0], 'dash': None, 'pen': 1, 'halftone': False}
    for k, sec in enumerate(td.get('m_SectionData') or []):
        sec = _u(sec)
        if sec.get('m_hideSection'): continue
        hs = [float(_u(r).get('m_dHeight') or 0) for r in sec.get('m_rows') or []]
        ws = [float(_u(c).get('m_dWidth') or 0) for c in sec.get('m_cols') or []]
        if not hs or not ws: continue
        cells = [(_u(rw) or {}).get('m_arrCells') or [] for rw in sec.get('m_tableCells') or []]
        sst = _u(sec.get('m_oStyle')) or {}
        ckt_cols = []
        if k == 1 and ncirc and len(hs) > 2:          # body: header row(s) as stored, then one row per circuit row of this placement (circuit texts not generated yet)
            body = hs[:2] + [hs[2]] * ncirc; cells = cells[:2]; hs = body
            ckt_cols = sorted(int((_u(c) or {}).get('m_column') or 0) for rw in cells for c in rw if (_u(c) or {}).get('m_text') == 'CKT')
        xs = [x0]
        for w in ws: xs.append(xs[-1] + w)
        yt = y
        for ri, h in enumerate(hs):
            if h <= 0: continue
            yb = yt - h
            out.append({'t': 'line', 'pts': [[xs[0], yb, 0], [xs[-1], yb, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
            for ci in range(1, len(ws) + 1):
                out.append({'t': 'line', 'pts': [[xs[ci], yt, 0], [xs[ci], yb, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
            for c in (cells[ri] if ri < len(cells) else []):
                c = _u(c) or {}
                txt = c.get('m_text')
                if not txt and str(c.get('m_cellType')) == '2':
                    pid = f.eid(c.get('m_paramId')); nm = names.get(pid)
                    val = pv.get(nm) if nm else None
                    if isinstance(val, int) and not isinstance(val, bool) and val > 0 and (params or {}).get(val):      # an element id (Distribution System 84111): its name ('120/208 Wye')
                        val = ((params[val].get('params') or {}).get('Type Name')) or val
                    txt = _fmt(val) + (' A' if nm in AMP_PARAMS and isinstance(val, float) else '') if val is not None else ''
                if not txt: continue
                ci = int(c.get('m_column') or 0)
                if ci <= 0: continue
                cs = _u(c.get('m_oTableCellStyle')) or {}
                size_pt = float(cs.get('m_textSize') or sst.get('m_textSize') or 9.0)
                ha = HALIGN.get(int(cs.get('m_horizontalAlignment') if cs.get('m_horizontalAlignment') is not None else sst.get('m_horizontalAlignment') or 0), 0)
                if ci + 1 >= len(xs): continue
                cx0, cx1 = xs[ci], xs[ci + 1]           # m_column counts the zero-width dummy column 0
                va = VALIGN.get(int(cs.get('m_verticalAlignment') if cs.get('m_verticalAlignment') is not None else sst.get('m_verticalAlignment') or 4), 1)
                oy = yt - pad if va == 0 else (yb + pad if va == 2 else yt - h / 2)
                pad = 1.8 * PT_FT
                ox = cx0 + pad if ha == 0 else (cx1 - pad if ha == 2 else (cx0 + cx1) / 2)
                out.append({'t': 'text', 'text': str(txt), 'origin': [ox, oy, 0], 'x': [1, 0, 0], 'size': size_pt * SIZE_K * 0.72 / 72.0 / 12.0,      # type size (feet); the SVG layer prints it at size / 0.72
                            'font': cs.get('m_fontName') or sst.get('m_fontName') or 'Arial', 'bold': bool(int(cs.get('m_flag') or 0) & 4),      # m_flag 5 on the bold labels, 1 on value cells
                            'halign': ha, 'valign': va, 'anchor': True, 'cond': [], 'gs': None, 'elem': inst_id})
            if len(ckt_cols) == 2 and ri >= 2 and os.environ.get('RVT_PANEL_CKT', '1') == '1':
                # two-column panel: circuit numbers 1, 3, 5... on the left, 2, 4, 6... on the right, one pair per circuit row (Revit 2024 PDF E301)
                n_ = 2 * (ri - 2) + 1
                for cc_, val_ in zip(ckt_cols, (n_, n_ + 1)):
                    if cc_ + 1 < len(xs):
                        out.append({'t': 'text', 'text': str(val_), 'origin': [(xs[cc_] + xs[cc_ + 1]) / 2, yt - h / 2, 0], 'x': [1, 0, 0], 'size': float(sst.get('m_textSize') or 9.0) * SIZE_K * 0.72 / 72.0 / 12.0,
                                    'font': sst.get('m_fontName') or 'Arial', 'bold': False, 'halign': 1, 'valign': 1, 'anchor': True, 'cond': [], 'gs': None, 'elem': inst_id})
            yt = yb
        # outline of the section
        out.append({'t': 'line', 'pts': [[xs[0], y, 0], [xs[0], yt, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
        out.append({'t': 'line', 'pts': [[xs[0], y, 0], [xs[-1], y, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
        y = yt
    return out
