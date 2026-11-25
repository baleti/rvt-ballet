"""elements owned by the sheet (detail lines, text, masking) are drawn over the viewports (2020 rme_basic E101: the sheet's 1.4 mm power riser
lines run across the riser views; drawn first they vanished under the views' fills: R .799 -> .870 against Revit's export)"""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import compose


class _SC:
    def __init__(self, dec, doc):
        self.doc = {'views': {1: {'kind': 'not-drawn-kind', 'name': 'V'}}}; self.sty = None
    def compose(self, sid):
        return {'extent': [0, 0, 100, 100], 'prims': [], 'viewports': [{'vp': {'view': 1, 'offset': [10, 10]}}]}


class _VD:
    def draw(self, sid, **k):
        return {'prims': [{'t': 'line', 'pts': [[0, 0], [1, 1]], 'style': {'w': 1.4, 'rgb': [0, 0, 0]}, 'layer': 'symbolic', 'elem': 5}]}


def _svg(monkeypatch):
    monkeypatch.setattr(compose, 'SheetComposer', _SC)
    return compose.sheet_svg(None, 7, drawer=_VD(), log=lambda *a: None)


def test_sheet_lines_after_viewports(monkeypatch):
    s = _svg(monkeypatch)
    assert s.index('not drawn yet') < s.rindex('<path')


def test_switch_restores_old_order(monkeypatch):
    os.environ['RVT_SHEET_OWN_ON_TOP'] = '0'
    try: s = _svg(monkeypatch)
    finally: os.environ.pop('RVT_SHEET_OWN_ON_TOP')
    assert s.rindex('<path') < s.index('not drawn yet')
