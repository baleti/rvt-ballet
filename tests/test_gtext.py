"""imported CAD text (GText in MasterImportSymbol graphics) becomes text prims (Revit 2022 PDF rst_basic S202 / S204 rebar tables)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import gfx


class F:
    def rec(self, i, *a): return {'fields': {'m_pFont': {'m_name': 'Arial'}}} if i == 5 else None
    def eid(self, x): return x
    def tagname(self, ptr): return {1: 'GText'}.get(ptr)


def _prim(align):
    c = gfx.Collector(F()); c.handles = {}
    o = {'m_textFragments': [{'m_text': 'Shape'}], 'm_point': [1.0, 2.0, 0.0], 'm_baseVec': [1, 0, 0], 'm_upVec': [0, 1, 0],
         'm_height': 0.2053, 'm_textAlign': align, 'm_fontId': 5}
    c.node({'ptr': 1, 'obj': o}, [], None)
    return [p for p in c.prims if p['t'] == 'text']


def test_gtext_prim():
    t = _prim(126)
    assert t and t[0]['text'] == 'Shape' and t[0]['font'] == 'Arial' and t[0]['halign'] == 1 and t[0]['valign'] == 1
    assert abs(t[0]['size'] - 0.2053 / gfx.GTEXT_EM) < 1e-12 and t[0]['origin'] == [1.0, 2.0, 0.0]
    t = _prim(0)
    assert t[0]['halign'] == 0 and t[0]['valign'] == 0          # table cells: point = top-left


def test_switch():
    os.environ['RVT_GTEXT'] = '0'
    try: assert _prim(0) == []
    finally: os.environ.pop('RVT_GTEXT')
