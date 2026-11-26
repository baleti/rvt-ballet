"""3D views print no scale in their viewport title and do not count for the sheet's Scale (Revit 2022/2023 PDFs of rst_basic S001/S202/S203, rme_basic M601)."""
from rvtsheets.sheet import SheetComposer


def _sc(kinds):
    c = SheetComposer.__new__(SheetComposer)
    c.doc = {'views': {i: {'name': 'v%d' % i, 'kind': k, 'scale': s} for i, (k, s) in enumerate(kinds)}, 'viewport_types': {1: {'show_label': True, 'title_family': 7}}}
    c._imp = False; c.seen = []
    c.symbol_prims = lambda sid, R, o, vals, eid, *a, **k: c.seen.append(vals) or []
    return c, {'viewports': [{'view': i, 'scale': 1 / s} for i, (k, s) in enumerate(kinds)]}


def test_sheet_scale_ignores_3d(monkeypatch):
    c, sh = _sc([('3d', 100), ('3d', 50), ('section', 10), ('3d', 200)])
    assert c.sheet_scale_text(sh) == '1 : 10'
    monkeypatch.setenv('RVT_3D_NOSCALE', '0')
    assert c.sheet_scale_text(sh) == 'As indicated'
    monkeypatch.delenv('RVT_3D_NOSCALE')
    c, sh = _sc([('section', 50), ('3d', 100), ('drafting', 25)])
    assert c.sheet_scale_text(sh) == 'As indicated'


def test_title_scale_blank_only_for_3d():
    c, sh = _sc([('3d', 100), ('section', 50)])
    for i in (0, 1):
        try: c.viewport_title({'type': 1, 'offset': [0, 0], 'id': i, 'view': i}, c.doc['views'][i])
        except Exception: assert len(c.seen) == i + 1      # later drawing steps are not under test
    assert c.seen[0]['View Scale'] == '' and c.seen[0]['Scale'] == '' and c.seen[1]['View Scale'] == '1 : 50'
