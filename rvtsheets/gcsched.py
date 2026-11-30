"""Graphical column schedule (DBViewGraphSchedColumn): a table of columns per page (m_columnsPerRow cells of m_meshWidth), one cell per grid intersection
(m_visGridIntPntArr, in the view's order), level lines at their true elevations across the page, level names/elevations in a side strip at both ends,
a 'Column Locations' row at the bottom. The columns' own symbolic graphics are drawn at the view origin by Revit's stored view; every instance is moved into its cell.
Measured against Revit's DXF of rst_basic view 1250040 (gt_views): lines at x 0, 2925, 3000 + 3000 n, right strip double line; page pitch height + heightBetween."""
import math, os
import numpy as np

FT = 304.8
LEVEL_CAT = -2000240
COLUMN_CAT = -2001330
COLUMN_TAG_CAT = -2005018


def _off(mm):
    return '(%d)' % round(mm) if abs(mm) >= 0.5 else ''


def _translate(p, dx, dy):
    q = dict(p)
    if 'pts' in q: q['pts'] = [[x + dx, y + dy] + list(rest) for x, y, *rest in q['pts']]
    if 'segs' in q: q['segs'] = [[[x + dx, y + dy] + list(rest) for x, y, *rest in sg] for sg in q['segs']]
    if 'loops' in q: q['loops'] = [[[x + dx, y + dy] + list(rest) for x, y, *rest in lp] for lp in q['loops']]
    if 'origin' in q: q['origin'] = [q['origin'][0] + dx, q['origin'][1] + dy] + list(q['origin'][2:])
    if 'anchor' in q and isinstance(q['anchor'], (list, tuple)): q['anchor'] = [q['anchor'][0] + dx, q['anchor'][1] + dy] + list(q['anchor'][2:])
    return q


def _xs(p):
    if 'pts' in p: return [pt[0] for pt in p['pts']]
    if 'segs' in p: return [pt[0] for sg in p['segs'] for pt in sg]
    if 'loops' in p: return [pt[0] for lp in p['loops'] for pt in lp]
    return []


def _type_name(f, eid):
    """the instance's type name (FamilySymbol 'Type Name' via the reader's parameters), '' when unknown"""
    try:
        P = f.params(); tid = ((P.get(eid) or {}).get('params') or {}).get('Family and Type')
        return str(((P.get(tid) or {}).get('params') or {}).get('Type Name') or '') if isinstance(tid, int) else ''
    except Exception: return ''


# measured Revit 2022 PDF baselines (pt): (name over line, elevation under line, 'Column Locations' under row top) per level font height
_LT = {'arial': (6.45, 13.05, 13.1), 'arial black': (10.0, 17.6, 15.9)}
_WIN = {'arial': 1.1172, 'arial black': 1.4102, 'trebuchet ms': 1.1611, 'georgia': 1.1362, 'verdana': 1.2153}


def level_text_baselines(font):
    """(name, elevation, location) baseline offsets in paper pt for the GCS level font; other fonts interpolate by their win height"""
    k = (font or 'Arial').lower()
    if k in _LT: return _LT[k]
    h = _WIN.get(k, _WIN['arial']); t = (h - _WIN['arial']) / (_WIN['arial black'] - _WIN['arial'])
    return tuple(a + t * (b - a) for a, b in zip(_LT['arial'], _LT['arial black']))


def _is_zero(s):
    try: return float(str(s).replace(',', '').strip()) == 0.0
    except ValueError: return False


def split_wide(ps, width):
    """(kept, dropped) column prims: a prim wider than any column (more than max(5 ft, 3 x the column's own width)) is a solid projected in the
    wrong frame (2020 rst_advanced 151662: 'segs' 218 ft wide and flat); it is neither drawn nor used for centring the member in its cell,
    and the member's outline (solid box) is drawn instead, as in Revit's export (S-2.1 P .714 -> .770, R .619 -> .678)"""
    lim = max(5.0, 3 * (width or 0.0))
    wide = [p for p in ps if _xs(p) and max(_xs(p)) - min(_xs(p)) > lim]
    return [p for p in ps if not any(p is w for w in wide)], wide


_FLOORS = {}
def _floor_boxes(f):
    """bounding boxes (min, max, feet) of the model's floors, once per file"""
    k = id(f)
    if k not in _FLOORS:
        import rvt_elemmesh as E
        out = []
        for r in f.recs('Floor'):
            try:
                bb = E.element_mesh(f.g, r['id']).get('bbox')
                if bb: out.append((np.asarray(bb[0], float), np.asarray(bb[1], float)))
            except Exception: pass
        _FLOORS.clear(); _FLOORS[k] = out
    return _FLOORS[k]


def trim_top(c0, c1, floors, eps=0.01):
    """top of a column member cut by a floor it reaches into: a floor whose plan box holds the column's centre and whose thickness spans the
    column top lowers the top to the floor's underside (Revit 2022 / 2023 PDFs of rst_advanced S-2.x: each storey's member stops 300 mm, the
    'Generic Concrete 300mm' slab, under the next level)"""
    cx, cy = (c0[0] + c1[0]) / 2, (c0[1] + c1[1]) / 2; top = c1[2]
    for a, b in floors:
        if a[0] - eps <= cx <= b[0] + eps and a[1] - eps <= cy <= b[1] + eps and a[2] - eps <= top <= b[2] + eps and c0[2] + eps < a[2] < top:
            top = a[2]
    return top


def _column_box(f, eid):
    """(smaller horizontal extent, z0, z1) of the column's solid in feet; z1 cut back to the underside of a floor it runs into"""
    try:
        import rvt_elemmesh as E
        bb = E.element_mesh(f.g, eid).get('bbox')
        c0, c1 = np.asarray(bb[0], float), np.asarray(bb[1], float); d = c1 - c0
        z1 = float(c1[2])
        if os.environ.get('RVT_GCS_FLOORCUT', '1') == '1':
            try: z1 = float(trim_top(c0, c1, _floor_boxes(f)))
            except Exception: pass
        return float(min(d[0], d[1])), float(c0[2]), z1
    except Exception: return None


def param_material(f, eid, mats):
    """material of a column whose solid faces carry none (-1, by category: every rst_basic member): its instance 'Structural Material', else
    its type's (rst_basic S205: HSS 1168302, 200UB 509467, 450 concrete 1177727); Revit fills the GCS member with it (2022 PDF: HSS 128/64/64 bands)"""
    try:
        P = f.params(); ip = (P.get(eid) or {}).get('params') or {}
        tid = ip.get('Family and Type'); tp = ((P.get(tid) or {}).get('params') or {}) if isinstance(tid, int) else {}
        for m in (ip.get('Structural Material'), tp.get('Structural Material')):
            if isinstance(m, int) and m in mats: return m
    except Exception: pass
    return None


def _column_fill(vd, f, eid):
    """colour of the column's material surface pattern: solid pattern -> its colour (Metal - Steel 128,64,64), other pattern -> its colour, none -> None"""
    try:
        import collections
        import rvt_elemmesh as E
        mats = vd.materials()
        c = collections.Counter(int(m) for m in (E.element_mesh(f.g, eid).get('mat') or []) if m is not None and int(m) in mats)
        mid = c.most_common(1)[0][0] if c else param_material(f, eid, mats) if os.environ.get('RVT_GCS_PARAMMAT', '1') == '1' else None
        if mid is None: return None
        sp = (mats[mid].get('surface_pattern') or {})
        col = sp.get('color')
        if not (isinstance(col, (list, tuple)) and len(col) >= 3 and sp.get('id') is not None): return None
        pat = vd.doc['fill_patterns'].get(sp['id']) or {}
        return list(col)[:3] if pat.get('solid') else [214, 214, 214]       # a hatched / stippled pattern (cast-in-place concrete) shows as a light grey tone at schedule scale
    except Exception: return None


def attr_font(f, fl, k):
    """font name of the k-th text attribute of a graphical column schedule view (m_aoAttrs[k].m_fontId -> FontElem m_pFont.m_name; order title,
    level, location as m_titleTextInfo / m_levelTextInfo / m_locationTextInfo): rst_advanced has 'Courier New', 'Arial Black', 'Arial' and
    Revit's 2022 PDF prints the level names / elevations in Arial-Black, 'Column Locations' in ArialMT"""
    try:
        at = fl.get('m_aoAttrs') or []
        if k >= len(at): return None
        a = at[k].get('obj', at[k]) if isinstance(at[k], dict) else {}
        r = f.rec(f.eid(a.get('m_fontId')))
        ft = (r or {'fields': {}})['fields'].get('m_pFont') or {}
        ft = ft.get('obj', ft) if isinstance(ft, dict) else {}
        return ft.get('m_name') or None
    except Exception: return None



def loc_key(sf):
    """Sort key of a grid in a column location label, from its plane (m_pSurface obj): lines running -y first, then lines along +x or -x,
    then +y, arcs (m_center) and unknown last. Fits all 23 labels of the 2022 / 2023 rst_advanced S-2.x PDFs: '.75-B.1', '.5-E', '.5-.25',
    'C-1.1', 'D.1-1' (D.1 runs -x, so a plain atan2 order put it after '1')."""
    if not isinstance(sf, dict) or 'm_center' in sf: return 2
    xv = sf.get('m_xVec')
    if not xv or len(xv) < 2: return 2
    if xv[1] < -0.5: return -1
    if xv[1] > 0.5: return 1
    return 0 if abs(xv[0]) >= 0.5 else 2

def loc_order(name, sf):
    """Full sort key of a grid in a column location label: arcs last, then a name starting with a digit after one that does not
    (rst_basic 2022 / 2023 S205: 'A(-102)-2', 'D-6', the -y number grid after the x letter grid; rst_advanced S-2.x: '.75-C', '.5-E', 'D.1-1'),
    then the axis fold of loc_key (RVT_GCS_LOCNAME=0: axis fold only, which printed '2-A' on rst_basic)."""
    k = loc_key(sf)
    if os.environ.get('RVT_GCS_LOCNAME', '1') != '1': return (k,)
    return (k == 2, (name or '')[:1].isdigit(), k)


def rebuild(dr_, f, v, prims, vd=None):
    """prims of the stored drawing -> prims of the schedule table"""
    r = f.rec(v['id']); fl = r['fields'] if r else {}
    cells = fl.get('m_visGridIntPntArr') or []
    if not cells: return prims
    if os.environ.get('RVT_GCS_DEBUG'): import sys; print('GCSFL', v['id'], {k_: v_ for k_, v_ in fl.items() if isinstance(v_, (int, float, str, bool)) or v_ is None}, file=sys.stderr); import collections as _c; print('GCSPR', v['id'], _c.Counter((p_.get('t'), p_.get('cat'), p_.get('layer')) for p_ in prims).most_common(12), [(p_.get('text'), p_.get('cat'), p_.get('elem')) for p_ in prims if p_.get('t') == 'text'][:12], file=sys.stderr); print('GCSFX', v['id'], {k_: v_ for k_, v_ in fl.items() if k_ != 'm_visGridIntPntArr' and not (isinstance(v_, (int, float, str, bool)) or v_ is None)}, file=sys.stderr)
    E = f.eid
    per = max(int(fl.get('m_columnsPerRow') or 20), 1)
    sc = v.get('scale') or 100
    mesh = round((fl.get('m_meshWidth') or 0.0984252) * FT * sc, 3); side = round((fl.get('m_sideWidth') or 0.0984252) * FT * sc, 3)
    above = (fl.get('m_heightAbove') or 0.0492126) * FT * sc; below = (fl.get('m_heightBelow') or 0.0984252) * FT * sc; between = (fl.get('m_heightBetween') or 0.0492126) * FT * sc
    # levels: elevation (mm) from the level's own drawn line, names/values from its two text prims
    lev = {}
    for p in prims:
        if p.get('cat') != LEVEL_CAT: continue
        d = lev.setdefault(p['elem'], {'texts': []})
        if p['t'] == 'line' and p.get('part') == 'line' and 'y' not in d: d['y'] = p['pts'][0][1] * FT
        elif p['t'] == 'text': d['texts'].append(p)
    levels = sorted([d for d in lev.values() if 'y' in d and d['texts']], key=lambda d: -d['y'])
    if not levels: return prims
    # a level unticked in 'Hidden Levels' (m_hiddenLevelIds) keeps its place in the extent (the segment still ends heightAbove over it) but gets
    # no line and no texts (2022 rst_advanced S-2.x: Roof hidden; Revit's top row runs from 03 Floor up 3800 mm + 15 mm with no Roof line)
    hid = {E(x) for x in (fl.get('m_hiddenLevelIds') or [])} if os.environ.get('RVT_GCS_HIDDENLEV', '1') == '1' else set()
    for e_, d in lev.items(): d['hidden'] = e_ in hid
    shown = [d for d in levels if not d['hidden']] or levels
    tmpl = dict(levels[0]['texts'][0]); tmpl['size'] = (fl.get('m_textSize') or 0.0078740157) * sc          # 2.4 mm paper text
    lvl_font = attr_font(f, fl, 1) if os.environ.get('RVT_GCS_LEVELFONT', '1') == '1' else None
    k_ = sc / 100.0
    # title row (m_titleHeight, model units) over each segment: Revit 2022 PDF of rst_advanced S-2.0..S-2.6 steps segments 577.1 pt = frame +
    # 4.60 mm title row (m_titleHeight 1.5085 ft at 1:100), title 'Structural Column Schedule' centred in it in the title attribute font
    # (Courier New BoldItalic 12 pt, baseline 2.7 pt over the row's lower line; T() origins hang the text below them)
    title_h = (fl.get('m_titleHeight') or 0.0) * FT if os.environ.get('RVT_GCS_TITLE', '1') == '1' else 0.0
    top = levels[0]['y'] + above; bot = levels[-1]['y'] - below; loc = bot + between      # bot = bottom edge of the 'Column Locations' row
    page_h = top + title_h - bot; pitch = page_h + between
    # cell label and columns
    names = {}
    def gname(g):
        if g not in names:
            gr = f.rec(g); names[g] = (gr['fields'].get('m_text') or '') if gr else ''
        return names[g]
    # name order (RVT_GCS_LOCORDER): see loc_key; the stored grid0 / grid1 order (by element id) gave '1.1-C'; RVT_GCS_LOCORDER=0 keeps grid1 first
    keys = {}
    def gkey(g):
        if g not in keys:
            gr = f.rec(g); sf = ((gr or {}).get('fields') or {}).get('m_pSurface') or {}
            keys[g] = loc_order(gname(g), sf.get('obj', sf) if isinstance(sf, dict) else {})
        return keys[g]
    cols = []
    for c in cells:
        g0, g1 = E(c['m_grid0Id']), E(c['m_grid1Id'])
        a = (gname(g1), _off(c['m_offset1'] * FT)); b = (gname(g0), _off(c['m_offset0'] * FT))
        if os.environ.get('RVT_GCS_LOCORDER', '1') == '1':
            if gkey(g0) < gkey(g1): a, b = b, a
        cols.append(('%s%s-%s%s' % (a + b), [E(x) for x in c['m_columnIdArr']]))
    # RVT_GCS_TAGGATE=1: the member type labels Revit prints are the view's own Structural Column Tags (stored text prims, cat -2005018, one per
    # member: 201 in rst_advanced's GCS view); a GCS view with none (rst_basic S205) prints no labels in any year
    tags_ = [p_ for p_ in prims if p_.get('t') == 'text' and p_.get('cat') == COLUMN_TAG_CAT and p_.get('origin')] if os.environ.get('RVT_GCS_TAGPOS', '0') == '1' else []
    used_ = set()
    labels_on = has_column_tags(prims) or os.environ.get('RVT_GCS_TAGGATE', '1') != '1'
    sym = {}
    for p in prims:
        if p.get('cat') == COLUMN_CAT and p.get('elem') is not None: sym.setdefault(p['elem'], []).append(p)
    out = []
    line = {'w': 0.1, 'rgb': [0, 0, 0], 'dash': None, 'pen': 1, 'halftone': False}
    def L(x0, y0, x1, y1, page_y):
        out.append({'t': 'line', 'pts': [[x0 / FT, (y0 + page_y) / FT], [x1 / FT, (y1 + page_y) / FT]], 'style': dict(line), 'layer': 'symbolic', 'paper': False, 'part': 'frame', 'elem': v['id']})
    def T(s, x, y, page_y, halign, font=None):
        t = dict(tmpl); t.update({'text': s, 'origin': [x / FT, (y + page_y) / FT], 'halign': halign, 'valign': 0, 'anchor': True, 'elem': v['id'], 'cat': None, 'part': 'text'})
        if font: t['font'] = font
        t.pop('layer', None); t['layer'] = 'text'
        out.append(t)
    # left / right strip texts (Revit 2022 PDFs of rst_basic S205: level font Arial, side 30 mm; rst_advanced S-2.2: Arial Black bold, side 50 mm):
    # baselines in paper pt, name over its level line / elevation under it / 'Column Locations' under its row's top line, grow with the LEVEL
    # font's height (win ascent + descent, em): Arial 6.45 / 13.05 / 13.1, Arial Black 10.0 / 17.6 / 15.9 (interpolated by that height for other
    # fonts); cell labels 24.6 pt under the row top in both. Strip texts start 0.049 x side width in (right strip 0.0745 x side after xr).
    if os.environ.get('RVT_GCS_TEXTFIT', '1') == '1':
        n_, e_, c_ = level_text_baselines(lvl_font)
        PT = 25.4 / 72 * 100 * k_                                    # model mm per paper pt
        dn, de, dl, dc = (n_ + 8.6) * PT, (e_ - 8.6) * PT, (c_ - 8.6) * PT, 564.7 * k_
        xl, xrr = 0.049 * side, 0.0745 * side
    else: dn, de, dl, dc, xl, xrr = 472.9, 215.1, 215.1, 621.1, 150.0, 225.0
    # Revit prints a BOLD level attribute (m_aoAttrs[1].m_bBold) by emitting every level name and elevation twice at one spot (an elevation
    # reading 0 once): rst_advanced 2022 / 2023 PDFs; rst_basic's plain level texts appear once
    a1 = (fl.get('m_aoAttrs') or [{}, {}])[1:2] or [{}]; a1 = a1[0].get('obj', a1[0]) if isinstance(a1[0], dict) else {}
    dbl = os.environ.get('RVT_GCS_DOUBLE', '1') == '1' and bool(a1.get('m_bBold'))
    npages = (len(cols) + per - 1) // per
    for k in range(npages):
        k0 = len(out)
        part = cols[k * per:(k + 1) * per]; n = len(part); py = -k * pitch
        width = side + n * mesh + side
        xr = side + n * mesh                                         # right strip starts here
        for y in [lv['y'] for lv in shown] + [top, bot, loc] + ([top + title_h] if title_h else []): L(0, y, width, y, py)
        # each strip has a double line next to the cells: 0.025 x the strip width apart (RVT_GCS_STRIPREL=1; Revit 2022 / 2023 PDFs: rst_basic S205
        # side 30 mm paper -> 0.75 mm, rst_advanced S-2.x side 50 mm -> 1.25 mm); RVT_GCS_STRIPREL=0: a constant 75 model mm (fits S205 only)
        sg_ = 0.025 * side if os.environ.get('RVT_GCS_STRIPREL', '1') == '1' else 75
        for x in [0, side - sg_, side] + [side + i * mesh for i in range(1, n + 1)] + [xr + sg_]: L(x, bot, x, top, py)
        L(0, top, 0, top + title_h, py); L(width, bot, width, top + title_h, py)
        if title_h and fl.get('m_title'):
            # Revit centres the title 5.35 pt (1.887 mm paper) RIGHT of the frame centre: rst_advanced 2022 / 2023 S-2.x PDFs, every segment, frame
            # widths 1559 and 1700 pt alike, so a constant in paper space, not width-dependent (fitted on the only titled schedule in the public
            # oracles; cause unknown: not a char advance, not the 75 mm strip lines; RVT_GCS_TITLEDX in paper mm, 0 = plain centre)
            tdx = float(os.environ.get('RVT_GCS_TITLEDX', '1.887')) * 100.0 * k_
            t = dict(tmpl); t.update({'text': fl['m_title'], 'origin': [(width / 2 + tdx) / FT, (top + 480.0 * k_ + py) / FT], 'halign': 1, 'valign': 0, 'anchor': True,
                                      'elem': v['id'], 'cat': None, 'part': 'title', 'size': tmpl['size'] * float(os.environ.get('RVT_GCS_LABELK', '1.25'))})
            at0 = (fl.get('m_aoAttrs') or [{}])[0]; at0 = at0.get('obj', at0) if isinstance(at0, dict) else {}
            fn0 = attr_font(f, fl, 0)
            if fn0: t['font'] = fn0
            t['bold'] = bool(at0.get('m_bBold')); t['italic'] = bool(at0.get('m_bItalic'))
            t.pop('layer', None); t['layer'] = 'text'; out.append(t)
        # Revit's 2022 PDF of rst_basic S205 writes each strip's level texts from the LOWEST level up (Foundation, Level Lower, Level 1 ...): the
        # same order keeps an elevation and the next level's name, which overlap on paper, separate words (RVT_GCS_TEXTUP=0: top down)
        order_ = list(reversed(shown)) if os.environ.get('RVT_GCS_TEXTUP', '1') == '1' else shown
        for x0 in (xl, xr + xrr):
            for lv in order_:
                names_ = lv['texts']
                if len(names_) >= 2:
                    for rep_ in range(2 if dbl else 1):
                        T(names_[0]['text'], x0, lv['y'] + dn, py, 0, lvl_font)
                        if rep_ == 0 or not _is_zero(names_[1]['text']): T(names_[1]['text'], x0, lv['y'] - de, py, 0, lvl_font)
            # RVT_GCS_LOCLEFT=1: 'Column Locations' only in the LEFT strip (Revit 2022 / 2023 PDFs of rst_basic S205 and rst_advanced S-2.0 / S-2.6:
            # one per segment, at the left strip's x; the right strip has level names and elevations only)
            if x0 == xl or os.environ.get('RVT_GCS_LOCLEFT', '1') != '1': T('Column Locations', x0, loc - dl, py, 0)
        for j, (lab, ids) in enumerate(part):
            cx = side + j * mesh + mesh / 2
            T(lab, cx, loc - dc, py, 1)
            for cid in ids:
                ps = sym.get(cid, [])
                bb_ = _column_box(f, cid) if vd is not None and os.environ.get('RVT_GCS_FILL', '1') == '1' else None
                ps, wide = split_wide(ps, bb_[0] if bb_ else 0.0) if os.environ.get('RVT_GCS_WIDEDROP', '1') == '1' else (ps, [])
                allx = [x for p in ps for x in _xs(p)]
                if not allx and not bb_: continue
                if not allx and os.environ.get('RVT_GCS_BOXONLY', '1') == '1': wide = wide or [None]      # no stored linework (upper storeys' columns): outline from the solid's box, like Revit draws every storey
                if bb_ and not wide and zero_width_only(allx) and os.environ.get('RVT_GCS_ZEROBOX', '1') == '1': wide = [None]      # only a zero-width stored centre line: Revit prints the member's box (2023 S-2.6 lower steel storey, 44 px box at 150 dpi)
                mx = (min(allx) + max(allx)) / 2 if allx else cx / FT
                if bb_ and os.environ.get('RVT_GCS_TYPELABEL', '1') == '1' and labels_on:
                    # Revit labels every member (each storey's column) with its type name, reading upward, CENTRED on the member's mid-height
                    # (2022 / 2023 PDFs of S-2.2: ending there left them 13.8 .. 15.3 pt low; RVT_GCS_LABELMID=0 restores the ending fit),
                    # centred on the member across; size 1.25 x the schedule text size (Revit 2022 PDF of rst_advanced S-2.1: ArialMT 12.0 pt for
                    # m_textSize 2.4 mm; 30 labels; measured on this one file)
                    tn_ = _type_name(f, cid)
                    if tn_:
                        t = dict(tmpl); t.update({'text': tn_, 'origin': [cx / FT, (bb_[1] + bb_[2]) / 2 + py / FT], 'x': [0.0, 1.0], 'halign': 1 if os.environ.get('RVT_GCS_LABELMID', '1') == '1' else 2, 'valign': 1, 'anchor': True, 'elem': cid, 'cat': None, 'part': 'typelabel',
                                                  'size': tmpl['size'] * float(os.environ.get('RVT_GCS_LABELK', '1.25'))})
                        # across, Revit sets the label LEFT of the member: its centre a constant 1.62 x the label size off the member line (2023 S-2.6,
                        # 150 dpi, 5 cells: 28.5 .. 29 px = 4.87 mm for a 3.0 mm label; bottom edge on the member, valign 2, was rejected: P .947 -> .919). Default 0: dx 1.62 fits cells x 1600-2900 but costs cells x 700-1300 and y 1100+ (S-2.6 P .947 -> .922)
                        # RVT_GCS_LABELDX_NARROW=1: the offset only for members drawn without a box (steel cells); boxed concrete cells keep the label centred (measured identical)
                        # RVT_GCS_LABELDX_STICK=1: the offset only for heavy stick members (no box, a vertical stored line heavier than 0.18 mm: the UC356
                        # upper storeys of 2023 S-2.6, word_diff dx +4.83 mm on all 6; their boxed lower storey and the 0.1 mm 450 / 750 members stay centred)
                        if os.environ.get('RVT_GCS_LABELDX_STICK', '1') == '1':
                            if heavy_stick(ps, wide): t['origin'] = [t['origin'][0] - float(os.environ.get('RVT_GCS_LABELDX', '1.62')) * t['size'], t['origin'][1]]
                        elif not (wide and os.environ.get('RVT_GCS_LABELDX_NARROW', '0') == '1'): t['origin'] = [t['origin'][0] - float(os.environ.get('RVT_GCS_LABELDX', '0')) * t['size'], t['origin'][1]]
                        tg_ = stored_tag(tags_, used_, tn_, cx / FT, mesh / 2 / FT, bb_[1] + py / FT, bb_[2] + py / FT)
                        if tg_ is not None:
                            # RVT_GCS_TAGPOS=1: the label IS the view's stored Structural Column Tag: print it where the tag is stored (centred on its
                            # origin). 2023 S-2.1 / S-2.5 / S-2.6: six 450mm tags stored 150-200 mm above mid-height, the UC356 tags 98-148 mm below
                            # and 475 mm left of the cell centre (one UC tag centred), = Revit's printed offsets (word_diff 3.8-5.2 pt, 4.83 mm)
                            t['origin'] = [tg_['origin'][0], tg_['origin'][1]]
                        elif tags_ and os.environ.get('RVT_GCS_TAGONLY', '0') == '1': t = None      # a member without a stored tag gets no label (2023 S-2.6: Revit prints none for 2 untagged members)
                        if t is not None: t.pop('layer', None); t['layer'] = 'text'; out.append(t)
                if wide and bb_:
                    x0_, x1_ = cx / FT - bb_[0] / 2, cx / FT + bb_[0] / 2; y0_, y1_ = bb_[1] + py / FT, bb_[2] + py / FT
                    out.append({'t': 'line', 'pts': [[x0_, y0_], [x1_, y0_], [x1_, y1_], [x0_, y1_], [x0_, y0_]], 'style': dict(line, w=0.18), 'elem': cid, 'cat': COLUMN_CAT, 'layer': 'projection', 'part': 'member'})
                col_ = _column_fill(vd, f, cid) if bb_ is not None and bb_[0] * FT >= float(os.environ.get('RVT_GCS_FILLMIN', '100')) else None
                if os.environ.get('RVT_GCS_DEBUG'): import sys; print('GCSDBG', cid, _type_name(f, cid), 'bb', None if bb_ is None else round(bb_[0] * FT), 'wide', len(wide), 'ps', [(round(min(_xs(p_)) * FT), round(max(_xs(p_)) * FT)) for p_ in ps if _xs(p_)][:6], 'col', col_, 'mx', round(mx * FT), 'w', [(p_.get('t'), (p_.get('style') or {}).get('w') if isinstance(p_.get('style'), dict) else p_.get('style'), len(p_.get('pts') or [])) for p_ in ps][:6], file=sys.stderr)
                if col_:        # the column's profile (smaller horizontal extent of its solid, base to top) carries its material surface pattern colour (Revit DXF: one S-COLS HATCH per column; HSS tubes are hollow rings, not filled here)
                    x0_, x1_ = cx / FT - bb_[0] / 2, cx / FT + bb_[0] / 2; y0_, y1_ = bb_[1] + py / FT, bb_[2] + py / FT
                    out.append({'t': 'fill', 'loops': [[[x0_, y0_], [x1_, y0_], [x1_, y1_], [x0_, y1_]]], 'color': col_, 'elem': cid, 'layer': 'surface_fill'})
                if wide and bb_ and os.environ.get('RVT_GCS_NOCENTRE', '1') == '1':
                    # Revit draws a boxed member (concrete 450 cells of 2023 S-2.6) as the box only: the narrow stored line inside it
                    # (a 1 px centre line at 150 dpi, under a quarter of the box width) is not on its PDF
                    # (21 rst_advanced S-2.x sheets 2020/22/23: P +.013 mean, R flat, words unchanged)
                    ps = drop_centre_lines(ps, bb_[0])
                for p in ps:
                    q = _translate(p, cx / FT - mx, py / FT)
                    # Revit's S-COLS lines are the thin default weight; RVT_GCS_STICKW=1: a member drawn without its box (steel stick, 2023 S-2.6 UC356 upper
                    # storeys) keeps its stored pen on its VERTICAL lines only (0.7 mm; the 0.7 mm horizontal flange caps are not heavy in Revit's PDF: Revit prints a 5 px round-capped band at 150 dpi there, ours was clamped to 1 px)
                    if isinstance(q.get('style'), dict) and not (os.environ.get('RVT_GCS_STICKW', '1') == '1' and keeps_pen(p, wide)): q['style'] = dict(q['style'], w=min(q['style'].get('w', 0.18), 0.18))
                    out.append(q)
        for q in out[k0:]: q['gcs_page'] = k            # segment index: a viewport shows only its own rows (Viewport m_rowsFrom..m_rowsThru)
    return out


def stored_tag(tags, used, text, x, half_w, y0, y1):
    """the stored column tag (text prim) of a member's label: same text, inside the member's cell (|dx| < half the cell width) and within the
    member's storey height; nearest to the storey mid-height; each tag used once. None when there is none"""
    best = None
    for i, t in enumerate(tags):
        if i in used or t.get('text') != text: continue
        tx, ty = t['origin'][0], t['origin'][1]
        if abs(tx - x) >= half_w or not (min(y0, y1) - 1e-6 <= ty <= max(y0, y1) + 1e-6): continue
        d = abs(ty - (y0 + y1) / 2)
        if best is None or d < best[0]: best = (d, i)
    if best is None: return None
    used.add(best[1]); return tags[best[1]]


def has_column_tags(prims):
    return any(p.get('t') == 'text' and p.get('cat') == COLUMN_TAG_CAT for p in prims)


def keeps_pen(p, wide):
    """stored GCS member line printed with its own pen (not the 0.18 mm clamp): a vertical line of a member drawn without its box"""
    return not wide and zero_width_only(_xs(p))


def heavy_stick(ps, wide):
    """GCS member drawn as a stick (no box) whose vertical stored line is heavier than the 0.18 mm default (steel UC upper storeys)"""
    return not wide and any(zero_width_only(_xs(p_)) and isinstance(p_.get('style'), dict) and p_['style'].get('w', 0) > 0.18 for p_ in ps)


def zero_width_only(allx):
    """True when a GCS member's stored linework is only a zero-width (vertical) centre line: Revit prints the member's box instead"""
    return bool(allx) and max(allx) - min(allx) < 1e-6


def drop_centre_lines(ps, box_w):
    """stored member lines of a boxed GCS member, without those narrower than a quarter of the box width (Revit prints the box only)"""
    return [p_ for p_ in ps if not _xs(p_) or max(_xs(p_)) - min(_xs(p_)) >= 0.25 * box_w]


def file_year(fn):
    """Revit release year a .rvt was saved by (first 20xx in its BasicFileInfo stream), or None"""
    try:
        import olefile, re
        with olefile.OleFileIO(fn) as o: t = o.openstream('BasicFileInfo').read().decode('utf-16-le', 'ignore')
        m = re.search(r'(20\d\d)', t); return int(m.group(1)) if m else None
    except Exception: return None


# Revit releases whose PDF export draws the other segments of a placed graphical column schedule (2022 PDFs: yes; 2023 PDFs and 2020 / 2021
# PNG exports: only the placement's own rows)
ALLFRAMES_YEARS = (2022,)


def segment(prims, rows, year=None):
    """prims of one placement of a graphical column schedule: Revit places the same GCS view on several sheets, each viewport showing segments
    m_rowsFrom..m_rowsThru (1-based); its m_offset already puts that segment in the viewport box (2020 rst_advanced S-2.0..S-2.6: rows 1..7,
    offsets step one segment pitch). Prims without a page (not rebuilt) are kept."""
    if not rows or rows[0] is None: return prims
    a, b = int(rows[0]) - 1, int(rows[1] if rows[1] is not None else rows[0]) - 1
    # Revit 2022's PDF export of such a placement still draws every OTHER segment's frame, title, level texts and location labels (beyond the
    # viewport, clipped only by the page), but no columns, fills or member type labels there (2022 rst_advanced S-2.2: segments above and
    # below the own rows carry frames and texts, no members)
    sw = os.environ.get('RVT_GCS_ALLFRAMES', 'auto')
    rest = ('frame', 'text', 'title') if sw == '1' or (sw == 'auto' and year in ALLFRAMES_YEARS) else ()
    return [p for p in prims if p.get('gcs_page') is None or a <= p['gcs_page'] <= b or (p.get('part') in rest and p.get('cat') is None)]
