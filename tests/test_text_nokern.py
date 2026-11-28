"""sheet / view SVGs switch kerning off (Revit's PDF text is not kerned: Snowdon P400 title words 81 -> 92 pct within 0.25 mm, ink P .914 -> .950)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import SVG, NOKERN_ATTR


def test_nokern(monkeypatch):
    assert 'font-kerning:none' in SVG((0, 0, 1, 1)).tostring()
    monkeypatch.setenv('RVT_TEXT_NOKERN', '0')
    assert NOKERN_ATTR() == '' and 'font-kerning' not in SVG((0, 0, 1, 1)).tostring()
