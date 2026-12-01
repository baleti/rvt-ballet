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
VA_INTERNAL = 10.763910416709722       # Revit's internal power unit per W / VA (ft2 for m2): stored 3875.0 prints '360 VA' (E301)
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


def _cover(c):
    """number of extra columns a merged cell spans to the right (m_coverRight; covered cells carry m_coverLeft = -1)"""
    try: n = int(c.get('m_coverRight') or 0)
    except (TypeError, ValueError): return 0
    return n if 0 < n < 1000 else 0


def _fit(txt, width_ft, size_pt, font, bold):
    """Revit cuts a value wider than its cell and ends it with '...' (E301: '1440...' for 1440 VA in a 12 mm column)"""
    try:
        from .viewdraw import _font
        F = _font(font or 'Arial', bold)
        if F is None: return txt
        k = size_pt * SIZE_K / 200.0            # _font is a 200 px face; width in points at the printed size
        wpt = lambda t: F.getlength(t) * k
        edge = os.environ.get('RVT_PANEL_FITEDGE', '1') == '1'
        # Revit keeps only the left pad: the cut text may end at the cell's right line, and a space before the '...' is dropped (Revit 2024 PDF
        # Snowdon E302 / E304, 205.2 pt cells: 'Lighting - Dwelling Unit Two Story Studio Unit-...' ends 0.2 pt inside the line, 'Live/Work Loft
        # Unit-1...'; ours cut to 'Unit...' / 'Unit-1 ...'). RVT_PANEL_FITEDGE=0: 1.8 pt pad on both sides, space kept (old)
        avail = width_ft * 72 * 12 - (2.2 if edge else 2 * 1.8)
        if wpt(txt) <= avail: return txt
        while txt and wpt(txt + '...') > avail: txt = txt[:-1]
        return (txt.rstrip() if edge else txt) + '...'
    except Exception: return txt


def circuits_by_slot(params, panel_name):
    """start slot -> circuit params (RbsElectricalSystem with Panel == the panel's name)"""
    out = {}
    for d in (params or {}).values():
        if d.get('class') != 'RbsElectricalSystem': continue
        pv = d.get('params') or {}
        if pv.get('Panel') != panel_name: continue
        try: out[int(pv.get('Start Slot'))] = pv
        except (TypeError, ValueError): pass
    return out


def circuit_cells(circ, nrows, heads):
    """(row, column, text, halign) of the circuit rows of a two-column three-phase panel. heads: heading text -> sorted columns
    ('CKT', 'Circuit Description', 'Trip', 'Poles' twice: left / right; 'A', 'B', 'C' once each, spanning two columns).
    Slot s: row (s-1)//2, left side when odd; a p-pole circuit holds slots s, s+2...; continuation rows show '--'; a row's phase is row % 3;
    the left circuit's load goes in the phase heading's column, the right circuit's in the next one (Revit 2024 PDF E301)."""
    out = []
    ph = [heads.get(x, [None])[0] for x in ('A', 'B', 'C')]
    for s0, pv in circ.items():
        side = 0 if s0 % 2 == 1 else 1; r0 = (s0 - 1) // 2; poles = int(pv.get('Number of Poles') or 1)
        for k in range(poles):
            r = r0 + k
            if r >= nrows: break
            first = k == 0
            for key, val, ha in (('Circuit Description', pv.get('Load Name') if first else '--', 0),
                                 ('Trip', ('%g A' % pv['Rating']) if first and isinstance(pv.get('Rating'), (int, float)) else '--', 1),
                                 ('Poles', str(poles) if first else '--', 1)):
                cols = heads.get(key) or []
                if len(cols) == 2 and val: out.append((r, cols[side], str(val), ha))
            pc = ph[r % 3]
            ld = pv.get('Apparent Load Phase ' + 'ABC'[r % 3])
            # a circuit's zero load on a phase prints '0 VA' (Revit 2024 PDF Snowdon E300 / E301 / E302 / E306: 33 such cells, multi-pole
            # continuation rows, the other side of a row, Solar PV generator circuits); RVT_PANEL_ZEROVA=0 leaves them blank as before
            zero_ok = os.environ.get('RVT_PANEL_ZEROVA', '1') == '1'
            if pc is not None and isinstance(ld, (int, float)) and not isinstance(ld, bool) and (ld or zero_ok):
                out.append((r, pc + side, '%d VA' % round(ld / VA_INTERNAL), 1))
    return out


def switchboard_cells(circ, nrows, heads):
    """(row, column, text, halign) of a switchboard's circuit rows (m_scheduleType 1): one row per slot, a circuit on its start slot's row, columns under
    'Circuit Description' / '# of Poles' / 'Frame Size' / 'Trip Rating' / 'Load' (Revit 2024 PDF E307: 'P406 3 400 A 100 A 16190 VA')"""
    out = []
    col = lambda k: (heads.get(k) or [None])[0]
    for s0, pv in circ.items():
        r = s0 - 1
        if not 0 <= r < nrows: continue
        num = lambda k, fmt: (fmt % pv[k]) if isinstance(pv.get(k), (int, float)) and not isinstance(pv.get(k), bool) else None
        for key, txt, ha in (('Circuit Description', pv.get('Load Name'), 0), ('# of Poles', num('Number of Poles', '%d'), 1),
                             ('Frame Size', num('Frame', '%g A'), 1), ('Trip Rating', num('Rating', '%g A'), 1),
                             ('Load', ('%d VA' % round(pv['Apparent Load'] / VA_INTERNAL)) if isinstance(pv.get('Apparent Load'), (int, float)) else None, 1)):
            if col(key) is not None and txt: out.append((r, col(key), str(txt), ha))
    return out


def unit_text(nm, val):
    """value of a panel parameter as Revit prints it: power in VA (internal / VA_INTERNAL, integer), currents in A, else plain"""
    if not isinstance(val, float) or not nm: return _fmt(val)
    if nm in AMP_PARAMS or 'Current' in nm: return '%d A' % round(val)
    if ('Load' in nm or 'Power' in nm) and 'Factor' not in nm: return '%d VA' % round(val / VA_INTERNAL)
    return _fmt(val)


def _dp(f, panel_id):
    r = f.rec(panel_id, 'FamilyInstance') if panel_id is not None else None
    return _u((r or {}).get('fields', {}).get('m_pDesignPropManager')) or {} if r else {}


def _find_key(o, key, depth=0):
    """first value stored under KEY anywhere in a decoded record (dicts / lists / {'obj': ..} wrappers)"""
    if depth > 8: return None
    o = _u(o)
    if isinstance(o, dict):
        if key in o: return o[key]
        it = o.values()
    elif isinstance(o, (list, tuple)): it = o
    else: return None
    for v in it:
        r = _find_key(v, key, depth + 1)
        if r is not None: return r
    return None


def class_order(f, view_fields):
    """load classification ids in the panel schedule view's own order (m_elemArrLoadClassifications), or None"""
    if os.environ.get('RVT_PANEL_LCORDER', '1') != '1': return None
    arr = _find_key(view_fields, 'm_elemArrLoadClassifications')
    return [f.eid(x) for x in arr] if isinstance(arr, list) and arr else None


def load_classes(f, panel_id, order=None):
    """[(name, connected, demand)] (internal power units) of a panel: m_pDesignPropManager.m_LCLoadMap (classification id ->
    (demand, connected), RVT_PANEL_LCSWAP), names from ElectricalLoadClassification.m_name. Rows follow ORDER (the schedule view's m_elemArrLoadClassifications:
    Revit 2024 PDF E300-E307, every panel: 'HVAC', 'Lighting - Dwelling Unit', 'Other', 'Receptacle', 'Power', i.e. that list, not by
    name); classes missing from it come after, by name"""
    names = {r['id']: (r['fields'].get('m_name') or '') for r in f.recs('ElectricalLoadClassification')}
    out = []
    for e in _dp(f, panel_id).get('m_LCLoadMap') or []:
        e = _u(e)
        if isinstance(e, (list, tuple)) and len(e) == 2: key, val = e
        elif isinstance(e, dict): key, val = e.get('first'), e.get('second')
        else: continue
        val = _u(val)
        if isinstance(val, dict) and isinstance(_u(val.get('second')), dict): key, val = val.get('first'), _u(val.get('second'))      # (id, (id, (demand, connected)))
        try: con, dem = float(val.get('first') or 0), float(val.get('second') or 0)
        except (TypeError, ValueError, AttributeError): continue
        if os.environ.get('RVT_PANEL_LCSWAP', '1') == '1':
            # the stored pair is (demand, connected): Revit 2024 PDF E300-E307, every row whose values differ ('Lighting - Dwelling Unit' 4860 VA
            # connected, 75.12 %, 3651 VA demand; 'Lighting - Exterior' 1300 VA, 125.00 %, 1625 VA). RVT_PANEL_LCSWAP=0: (connected, demand) (old)
            con, dem = dem, con
        cid = f.eid(key)
        if cid in names: out.append((names[cid], con, dem, cid))
    rank = {c: i for i, c in enumerate(order or [])}
    out.sort(key=lambda t: (rank.get(t[3], len(rank)), t[0].lower()))
    return [t[:3] for t in out]


def panel_totals(f, panel_id, params, pv):
    """computed panel values Revit does not store as parameters: per-phase Total Load (sum of the circuits' True Load Phase X:
    P109 phase C 6833 VA = 6757 + 80 VA lighting at power factor 0.95), per-phase currents (sum of the circuits' Apparent Current Phase X;
    Revit's differs by up to 4 A on some panels, rule open), Total Connected / Estimated Demand Current = S / (sqrt(3) V_LL) on a three-phase
    distribution system, S / V_LL otherwise (E301: 24396 VA at 208 V -> 68 A), and the stored totals m_dApparentLoad / m_dDemandLoad"""
    import math
    out = {}
    circ = circuits_by_slot(params, pv.get('Panel Name'))
    for p in 'ABC':
        out['Apparent Load Phase ' + p] = sum(float(c.get('True Load Phase ' + p) or 0) for c in circ.values())
        out['Current Phase ' + p] = sum(float(c.get('Apparent Current Phase ' + p) or 0) for c in circ.values())
    dp = _dp(f, panel_id)
    con, dem = dp.get('m_dApparentLoad'), dp.get('m_dDemandLoad')
    if isinstance(con, float): out['Total Connected Apparent Power'] = con
    if isinstance(dem, float): out['Total Demand Apparent Power'] = dem
    ds = ((params or {}).get(pv.get('Distribution System')) or {}).get('params') or {}
    if isinstance(pv.get('Panel'), str) and pv.get('Panel'): out['Supply From'] = pv['Panel']        # the panel feeding this one (E301 P108: 'MB13')
    if ds.get('Phase') in (0, 1): out['Number of Phases'] = 3 if ds['Phase'] == 1 else 1               # distribution system: Phase 1 = three phase ('Phases: 3')
    if isinstance(ds.get('Wires'), int) and ds['Wires'] > 0: out['Number of Wires'] = ds['Wires']      # 'Wires: 4'
    tp = ((params or {}).get(pv.get('Type Id')) or {}).get('params') or {}
    for k_, v_ in tp.items():                    # a parameter missing on the panel comes from its type (Mounting 'Recessed', Enclosure 'Type 1')
        nm_ = k_.split('|')[0]
        if nm_ not in pv and nm_ not in out and v_ not in (None, ''): out[nm_] = v_
    vt = ((params or {}).get(ds.get('Line to Line Voltage')) or {}).get('params') or {}
    vll = vt.get('Actual Voltage')
    if isinstance(vll, float) and vll > 0:
        vll /= VA_INTERNAL; k = math.sqrt(3) if ds.get('Phase') == 1 else 1.0
        for nm, s in (('Total Connected Current', con), ('Total Estimated Demand Current', dem)):
            if isinstance(s, float): out[nm] = s / VA_INTERNAL / (k * vll)
    return out


def class_cells(heads, classes, row0=2):
    """(row, column, text, halign) of the load summary rows: one row per classification from row0, columns under the headings
    'Load Classification' / 'Connected Load' / 'Demand Factor' / 'Estimated Demand' (factor = demand / connected, '100.00%'; '0.00%' when nothing connected)"""
    out = []
    col = {k: (heads.get(k) or [None])[0] for k in ('Load Classification', 'Connected Load', 'Demand Factor', 'Estimated Demand')}
    for i, (nm, con, dem) in enumerate(classes):
        r = row0 + i
        for key, txt, ha in (('Load Classification', nm, 0), ('Connected Load', '%d VA' % round(con / VA_INTERNAL), 1),
                             ('Demand Factor', '%.2f%%' % (100.0 * dem / con if con else 0.0), 1), ('Estimated Demand', '%d VA' % round(dem / VA_INTERNAL), 1)):
            if col[key] is not None: out.append((r, col[key], txt, ha))
    return out


def circuit_row_heights(hs, tail, ncirc):
    """heights of the ncirc circuit rows: the template's own rows hs[2:tail] where it has them, then its first circuit row's height
    (Revit 2024 PDF Snowdon E304: the 20th circuit row is 15 pt, the others 13.5; one height for all put every row below it 1.5 pt low)"""
    own = os.environ.get('RVT_PANEL_ROWH', '1') == '1'
    return [hs[2 + i] if own and 2 + i < tail and hs[2 + i] > 0 else hs[2] for i in range(ncirc)]


def cell_borders(f, rows):
    """{(row, column): (top, bottom, left, right) booleans} from the cells' m_oTableCellStyle border line styles (-1: none, a line style:
    drawn). A cell without a style continues its left neighbour: that cell's top / bottom and its right border on both sides (Snowdon E304:
    header value cells unstyled next to '--L-' labels -> no rules; body Circuit Description / Trip unstyled next to 'LLLL' -> full grid)."""
    out = {}; vb = []
    for ri, rw in enumerate(rows):
        prev = None
        for c in sorted(((_u(c) or {}) for c in rw), key=lambda c: int(c.get('m_column') or 0)):
            ci = int(c.get('m_column') or 0)
            cs = _u(c.get('m_oTableCellStyle')) or {}
            ks = ('m_borderTopLineStyle', 'm_borderBottomLineStyle', 'm_borderLeftLineStyle', 'm_borderRightLineStyle')
            if all(cs.get(k) is None for k in ks):
                b = (prev[0], prev[1], prev[3], prev[3]) if prev else None
            else:
                b = tuple(cs.get(k) is not None and f.eid(cs.get(k)) not in (-1, None) for k in ks)
            if b is not None and os.environ.get('RVT_PANEL_VMERGE', '1') == '1':
                ct = c.get('m_coverTop'); cb = c.get('m_coverBottom')
                try: ct = int(ct or 0); cb = int(cb or 0)
                except (TypeError, ValueError): ct = cb = 0
                if ct in (-1, 4294967295): b = (False, b[1], b[2], b[3])      # covered by the cell above (vertical merge): no rule on its top
                if 0 < cb < 1000:                                              # merged down over cb rows: its bottom rule moves to the last of them
                    vb.append((ri + cb, ci, b[1])); b = (b[0], False, b[2], b[3])
            if b is not None: out[(ri, ci)] = b
            prev = b
            for j in range(1, _cover(c) + 1):
                if b is not None: out.setdefault((ri, ci + j), (b[0], b[1], False, b[3]))
    for r_, c_, bot in vb:                    # Snowdon E301 footer: 'Notes:' row, then one cell spanning two rows (m_coverBottom 1 / m_coverTop -1)
        if (r_, c_) in out: t_ = out[(r_, c_)]; out[(r_, c_)] = (t_[0], t_[1] or bot, t_[2], t_[3])
    return out


def phase_shading(cells, hs, xs, y0, ncirc, bg, eid):
    """inactive phase load cells: circuit row r (0-based) is on phase r mod n of the heading phases (A, B, C); the other phase columns of that
    row (each spanning its sub-columns) get the template's m_oInactivePhaseloadStyle background (Revit 2024 PDF Snowdon E304: 756 grey 216
    cells, 9 panels x 21 rows x 2 phases x 2 sub-columns)"""
    ph = []
    for rw in cells[:2]:
        for c in rw:
            c = _u(c) or {}
            if (c.get('m_text') or '').strip() in ('A', 'B', 'C'):
                ci = int(c.get('m_column') or 0); ph.append(((c['m_text'].strip()), ci, ci + 1 + _cover(c)))
    ph.sort()
    if len(ph) < 2: return []
    rgb = [bg & 255, (bg >> 8) & 255, (bg >> 16) & 255]
    out = []; yt = y0 - hs[0] - hs[1]
    for r in range(ncirc):
        if 2 + r >= len(hs): break
        yb = yt - hs[2 + r]
        for j, (_, a, b) in enumerate(ph):
            if j == r % len(ph) or b >= len(xs): continue
            out.append({'t': 'fill', 'loops': [[[xs[a], yt, 0], [xs[b], yt, 0], [xs[b], yb, 0], [xs[a], yb, 0]]], 'color': rgb, 'elem': eid, 'cond': [], 'layer': 'surface_fill'})
        yt = yb
    return out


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
    calc = os.environ.get('RVT_PANEL_TOTALS', '1') == '1'
    if calc:          # computed values (Total Load / Amps per phase, totals, currents) where the panel stores none or only internal units
        try: pv = dict(pv, **{k_: v_ for k_, v_ in panel_totals(f, tgt, params, pv).items() if not isinstance(pv.get(k_), (int, float)) or k_.startswith('Total')})
        except Exception: pass
    names = _param_names()
    slots = td.get('m_numberOfSlots')
    sw = td.get('m_scheduleType') == 1 and os.environ.get('RVT_PANEL_SWITCHBOARD', '1') == '1'
    if ncirc and isinstance(slots, int) and slots > 0 and os.environ.get('RVT_PANEL_SLOTROWS', '1') == '1':
        ncirc = min(ncirc, slots if sw else (slots + 1) // 2)      # a two-column panel has slots / 2 circuit rows (E301: 42 slots -> 21 rows; the segment says 22, Revit draws 21); a switchboard (m_scheduleType 1) one row per slot (E307: 12)
    out = []; x0, y = float(org[0]), float(org[1])
    fills = []
    ina = _u(td.get('m_oInactivePhaseloadStyle')) or {}
    ina_bg = ina.get('m_backgroundColor')
    line = {'w': 0.085, 'rgb': [0, 0, 0], 'dash': None, 'pen': 1, 'halftone': False}
    for k, sec in enumerate(td.get('m_SectionData') or []):
        sec = _u(sec)
        if sec.get('m_hideSection'): continue
        hs = [float(_u(r).get('m_dHeight') or 0) for r in sec.get('m_rows') or []]
        ws = [float(_u(c).get('m_dWidth') or 0) for c in sec.get('m_cols') or []]
        if not hs or not ws: continue
        cells = [(_u(rw) or {}).get('m_arrCells') or [] for rw in sec.get('m_tableCells') or []]
        sst = _u(sec.get('m_oStyle')) or {}
        ckt_cols = []; circ_rows = None
        bcells = None                       # rows whose cell styles give the borders (circuit rows: the template's first circuit row)
        sec_heads = {}
        for rw in cells:
            for c in rw:
                c = _u(c) or {}
                if c.get('m_text'): sec_heads.setdefault(c['m_text'].strip(), []).append(int(c.get('m_column') or 0))
        if calc and 'Load Classification' in sec_heads:        # load summary: one row per classification of the panel (m_LCLoadMap)
            circ_rows = {}
            for (rr, cc_, val_, ha_) in class_cells({k_: sorted(v_) for k_, v_ in sec_heads.items()}, load_classes(f, tgt, class_order(f, vf))): circ_rows.setdefault(rr - 2, []).append((rr, cc_, val_, ha_))
            lc_rows = True
        else: lc_rows = False
        if k == 1 and ncirc and len(hs) > 2:          # body: header row(s) as stored, then one row per circuit row of this placement (circuit texts not generated yet)
            def _has(rw): return any((_u(c) or {}).get('m_text') or str((_u(c) or {}).get('m_cellType')) == '2' for c in rw)
            tail = next((i for i in range(2, len(cells)) if _has(cells[i])), len(hs))      # rows after the circuit block (Total Load / Total Amps) are kept as stored
            # the template's own circuit row heights where it has them (Revit 2024 PDF Snowdon E304: the 20th circuit row is 15 pt, the rest 13.5)
            body = hs[:2] + circuit_row_heights(hs, tail, ncirc) + hs[tail:]; bcells = cells[:2] + [cells[2] if len(cells) > 2 else []] * ncirc + cells[tail:]
            cells = cells[:2] + [[] for _ in range(ncirc)] + cells[tail:]; hs = body
            ckt_cols = sorted(int((_u(c) or {}).get('m_column') or 0) for rw in cells for c in rw if (_u(c) or {}).get('m_text') == 'CKT')
            if os.environ.get('RVT_PANEL_CIRCUITS', '1') == '1' and (len(ckt_cols) == 2 or (sw and len(ckt_cols) == 1)):
                heads = {}
                for rw in cells:
                    for c in rw:
                        c = _u(c) or {}
                        if c.get('m_text'): heads.setdefault(c['m_text'].strip(), []).append(int(c.get('m_column') or 0))
                heads = {k_: sorted(v_) for k_, v_ in heads.items()}
                circ_rows = {}
                cf = switchboard_cells if len(ckt_cols) == 1 else circuit_cells
                for (rr, cc_, val_, ha_) in cf(circuits_by_slot(params, pv.get('Panel Name')), ncirc, heads): circ_rows.setdefault(rr, []).append((rr, cc_, val_, ha_))
        xs = [x0]
        for w in ws: xs.append(xs[-1] + w)
        if k == 1 and ncirc and isinstance(ina_bg, int) and ina_bg != 16777215 and os.environ.get('RVT_PANEL_PHASE_SHADE', '1') == '1':
            fills += phase_shading(cells, hs, xs, y, ncirc, ina_bg, inst_id)
        yt = y
        bmap = cell_borders(f, bcells if bcells is not None else cells) if os.environ.get('RVT_PANEL_BORDERS', '1') == '1' else None
        vis = [j for j in range(len(hs)) if hs[j] > 0]
        for ri, h in enumerate(hs):
            if h <= 0: continue
            yb = yt - h
            if bmap is not None:
                # per-cell borders (Revit 2024 PDF Snowdon E304: the header block has no inner rules, the body a full grid)
                nxt = next((j for j in vis if j > ri), None)
                for ci in range(1, len(ws)):
                    a_ = bmap.get((ri, ci)); b_ = bmap.get((nxt, ci)) if nxt is not None else None
                    if (a_ and a_[1]) or (b_ and b_[0]) or nxt is None:
                        out.append({'t': 'line', 'pts': [[xs[ci], yb, 0], [xs[ci + 1], yb, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
            else: out.append({'t': 'line', 'pts': [[xs[0], yb, 0], [xs[-1], yb, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
            covered = set()           # column boundaries inside merged cells of this row (m_coverRight: the cell spans that many more columns)
            for c in (cells[ri] if ri < len(cells) else []):
                c = _u(c) or {}; n_ = _cover(c)
                for j in range(1, n_ + 1): covered.add(int(c.get('m_column') or 0) + j)
            for ci in range(1, len(ws) + 1):
                if ci in covered: continue
                if bmap is not None and ci < len(ws):
                    l_ = bmap.get((ri, ci - 1)); r_ = bmap.get((ri, ci))
                    if not ((l_ and l_[3]) or (r_ and r_[2])): continue
                out.append({'t': 'line', 'pts': [[xs[ci], yt, 0], [xs[ci], yb, 0]], 'style': dict(line), 'elem': inst_id, 'cond': []})
            for c in (cells[ri] if ri < len(cells) else []):
                c = _u(c) or {}
                txt = c.get('m_text')
                if not txt and str(c.get('m_cellType')) == '2':
                    pid = f.eid(c.get('m_paramId')); nm = names.get(pid)
                    val = pv.get(nm) if nm else None
                    if isinstance(val, int) and not isinstance(val, bool) and val > 0 and (params or {}).get(val):      # an element id (Distribution System 84111): its name ('120/208 Wye')
                        val = ((params[val].get('params') or {}).get('Type Name')) or val
                    txt = (unit_text(nm, val) if calc else _fmt(val) + (' A' if nm in AMP_PARAMS and isinstance(val, float) else '')) if val is not None else ''
                if not txt: continue
                ci = int(c.get('m_column') or 0)
                if ci <= 0: continue
                cs = _u(c.get('m_oTableCellStyle')) or {}
                size_pt = float(cs.get('m_textSize') or sst.get('m_textSize') or 9.0)
                ha = HALIGN.get(int(cs.get('m_horizontalAlignment') if cs.get('m_horizontalAlignment') is not None else sst.get('m_horizontalAlignment') or 0), 0)
                if ci + 1 >= len(xs): continue
                cx0, cx1 = xs[ci], xs[min(ci + 1 + _cover(c), len(xs) - 1)]           # m_column counts the zero-width dummy column 0; merged cells span m_coverRight more columns ('A' over 2)
                va = VALIGN.get(int(cs.get('m_verticalAlignment') if cs.get('m_verticalAlignment') is not None else sst.get('m_verticalAlignment') or 4), 1)
                pad = 1.8 * PT_FT
                oy = yt - pad if va == 0 else (yb + pad if va == 2 else yt - h / 2)
                ox = cx0 + pad if ha == 0 else (cx1 - pad if ha == 2 else (cx0 + cx1) / 2)
                out.append({'t': 'text', 'text': str(txt), 'origin': [ox, oy, 0], 'x': [1, 0, 0], 'size': size_pt * SIZE_K * 0.72 / 72.0 / 12.0,      # type size (feet); the SVG layer prints it at size / 0.72
                            'font': cs.get('m_fontName') or sst.get('m_fontName') or 'Arial', 'bold': bool(int(cs.get('m_flag') or 0) & 4),      # m_flag 5 on the bold labels, 1 on value cells
                            'halign': ha, 'valign': va, 'anchor': True, 'cond': [], 'gs': None, 'elem': inst_id})
            if circ_rows is not None and (2 <= ri < 2 + (ncirc or 0) or (lc_rows and ri >= 2)):
                for (rr, cc_, val_, ha_) in circ_rows.get(ri - 2, []):
                    if cc_ + 1 >= len(xs): continue
                    sz_ = float(sst.get('m_textSize') or 9.0); fnt_ = sst.get('m_fontName') or 'Arial'
                    val_ = _fit(val_, xs[cc_ + 1] - xs[cc_], sz_, fnt_, False)
                    ox_ = xs[cc_] + 1.8 * PT_FT if ha_ == 0 else (xs[cc_] + xs[cc_ + 1]) / 2
                    out.append({'t': 'text', 'text': val_, 'origin': [ox_, yt - h / 2, 0], 'x': [1, 0, 0], 'size': sz_ * SIZE_K * 0.72 / 72.0 / 12.0,
                                'font': fnt_, 'bold': False, 'halign': ha_, 'valign': 1, 'anchor': True, 'cond': [], 'gs': None, 'elem': inst_id})
            if sw and len(ckt_cols) == 1 and 2 <= ri < 2 + (ncirc or 0) and ckt_cols[0] + 1 < len(xs):       # switchboard: circuit numbers 1..slots, one per row (E307)
                out.append({'t': 'text', 'text': str(ri - 1), 'origin': [(xs[ckt_cols[0]] + xs[ckt_cols[0] + 1]) / 2, yt - h / 2, 0], 'x': [1, 0, 0], 'size': float(sst.get('m_textSize') or 9.0) * SIZE_K * 0.72 / 72.0 / 12.0,
                            'font': sst.get('m_fontName') or 'Arial', 'bold': False, 'halign': 1, 'valign': 1, 'anchor': True, 'cond': [], 'gs': None, 'elem': inst_id})
            if len(ckt_cols) == 2 and 2 <= ri < 2 + (ncirc or 0) and os.environ.get('RVT_PANEL_CKT', '1') == '1':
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
    return fills + out
