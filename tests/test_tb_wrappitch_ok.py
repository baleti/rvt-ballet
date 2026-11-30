"""(c7x-opussheetpub, RVT_TB_WRAPPITCH_OK; case from c1x-opussheetwords test_rtf_wrappitch) a rich text that wraps in its layout box keeps the font's line pitch when the stored text height gives an implausible one
(Revit 2024 PDF Snowdon cover consultant block 'Landscape Architecture & / Community Planning:': 23.8 pt at 19 pt Trebuchet, stored height 28.6 pt)"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import SVG
from rvtsheets.decode import FT_MM

PT = 25.4 / 72


def _dys():
    s = SVG((0, 0, 4, 2))
    txt = 'Landscape Architecture & Community Planning:\n\nDagny Taggart, LTD\nBrownsville, PA 52872'
    p = {'t': 'text', 'text': txt, 'origin': [1, 1, 0.0], 'x': [1, 0, 0], 'size': 0.015625, 'font': 'Trebuchet MS', 'halign': 0,
         'rtf': {}, 'runs': None, 'box': [0.35, 0.5], 'text_box': [0.35, 5 * 28.6 * PT / FT_MM], 'text_off': [0, 0]}
    s.text(p)
    part = s.parts[-1]
    return part.count('<tspan'), [float(y) / PT for y in re.findall(r' dy="([-0-9.]+)"', part)]


def test_wrapped_pitch_is_font_pitch(monkeypatch):
    monkeypatch.delenv('RVT_TB_WRAPPITCH_OK', raising=False)
    n, dy = _dys()
    assert n == 4 and abs(dy[1] - 23.9) < 0.2 and abs(dy[2] - 2 * 23.9) < 0.3 and abs(dy[3] - 23.9) < 0.2


def test_switch_off_keeps_old(monkeypatch):
    monkeypatch.setenv('RVT_TB_WRAPPITCH_OK', '0')
    n, dy = _dys()
    assert abs(dy[1] - 28.6) < 0.2
