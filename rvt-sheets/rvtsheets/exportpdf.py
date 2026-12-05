"""rvt-sheets export-pdf FILE --set NAME [--first N] [--sheets 1060,1061] [--out DIR]
Reads a saved sheet set (ViewSheetSet: m_name, m_orderedViewSheetList.m_dbDrawingIds, stored order = Revit print order) from the file and writes one PDF per sheet
(named by sheet number) into DIR (default: current directory). --sheets exports the listed sheet numbers instead of a set."""
import os, sys, re
from .reader import ob, path


def _ids(v):
    out = []
    for x in v or []:
        x = ob(x)
        if isinstance(x, dict): x = x.get('m_id', x.get('id'))
        if x is not None: out.append(int(x))
    return out


def set_members(f, name):
    """ViewSheetSet called `name` (case-insensitive exact) -> list of DBDrawing ids in stored order; KeyError lists the available sets"""
    sets = {}
    for r in f.recs('ViewSheetSet'):
        fl = r['fields']
        lst = path(fl, 'm_orderedViewSheetList', 'm_dbDrawingIds')
        if lst is None: lst = fl.get('m_sViewSheetIds')          # 2021 files: DBDrawing ids under m_sViewSheetIds
        sets[str(ob(fl.get('m_name')))] = _ids(lst)
    for n, m in sets.items():
        if n.strip().lower() == name.strip().lower(): return m
    raise KeyError('no sheet set %r; available: %s' % (name, ', '.join(sorted(sets)) or 'none'))


def sheets_for_drawings(f, summary_sheets, drawing_ids):
    """map DBDrawing ids to summary sheet dicts (by the sheet record's m_dbDrawingId, else sheet id + 3), keeping the given order"""
    by_dr = {}
    for s in summary_sheets:
        r = f.rec(s['id']); d = None
        if r:
            d = r['fields'].get('m_dbDrawingId'); d = f.eid(ob(d)) if d is not None else None
        by_dr[d if d not in (None, -1) else s['id'] + 3] = s
    miss = [d for d in drawing_ids if d not in by_dr]
    return [by_dr[d] for d in drawing_ids if d in by_dr], miss


def safe_name(number):
    return re.sub(r'[^A-Za-z0-9._-]+', '_', str(number)) or 'sheet'


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='rvt-sheets export-pdf'); ap.add_argument('file')
    ap.add_argument('--set', dest='set_name'); ap.add_argument('--first', type=int); ap.add_argument('--sheets'); ap.add_argument('--out', default='.')
    a = ap.parse_args(argv)
    if not a.set_name and not a.sheets: ap.error('give --set NAME or --sheets N,N')
    from .drawings import Model
    from .pdf import model_pdf
    m = Model(os.path.abspath(a.file), allow_stale=True)
    if m._summary is None:
        m.decoder(); m._summary = m._make_summary()
    allsh = m._summary['sheets']
    if a.sheets:
        want = [x.strip() for x in a.sheets.split(',') if x.strip()]
        chosen = [next((s for s in allsh if str(s['number']) == w), None) for w in want]
        if None in chosen: sys.exit('sheet number not found: %s' % want[chosen.index(None)])
    else:
        f = m.decoder()[0].f
        try: dr = set_members(f, a.set_name)
        except KeyError as ex: sys.exit(str(ex.args[0]))
        chosen, miss = sheets_for_drawings(f, allsh, dr)
        if miss: print('warning: %d set members without a sheet: %s' % (len(miss), miss), file=sys.stderr)
    if a.first: chosen = chosen[:a.first]
    os.makedirs(a.out, exist_ok=True)
    for s in chosen:
        out = os.path.join(a.out, safe_name(s['number']) + '.pdf')
        model_pdf(m, [s['id']], os.path.abspath(out)); print('wrote', out)


if __name__ == '__main__': main()
