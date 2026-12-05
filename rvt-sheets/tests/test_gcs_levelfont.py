"""graphical column schedule level texts use the view's level text font (m_aoAttrs[1].m_fontId; Revit 2022 PDF rst_advanced: Arial-Black)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.gcsched import attr_font


class F:
    def __init__(self, recs): self.r = recs
    def rec(self, i, *a): return self.r.get(i)
    def eid(self, x): return x


def test_level_font_from_view_attributes():
    f = F({93: {'fields': {'m_pFont': {'m_name': 'Courier New'}}}, 96: {'fields': {'m_pFont': {'obj': {'m_name': 'Arial Black'}}}}, 99: {'fields': {'m_pFont': {'m_name': 'Arial'}}}})
    fl = {'m_aoAttrs': [{'m_fontId': 93}, {'obj': {'m_fontId': 96}}, {'m_fontId': 99}]}
    assert attr_font(f, fl, 1) == 'Arial Black' and attr_font(f, fl, 2) == 'Arial'
    assert attr_font(f, {}, 1) is None and attr_font(f, {'m_aoAttrs': [{'m_fontId': 5}]}, 0) is None
