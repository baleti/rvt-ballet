"""RVT_TB_BOTGROW: a bottom-aligned label wrapped past its one-line box grows upward, its last line stays at the one-line baseline
(Revit 2022 / 2023 PDF rst_advanced S-3.0 viewport title 'TYPICAL BOLTED MOMENT' / 'CONNECTION')"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import SVG


def _dys(text):
    s = SVG((0, 0, 4, 2))
    p = {'t': 'text', 'text': text, 'origin': [3.2, 0.44, 0.0], 'x': [1, 0, 0], 'size': 0.0143, 'font': 'Arial', 'halign': 0, 'valign': 2,
         'anchor': True, 'box': [0.25, 0.0237], 'label': True, 'width_scale': 1.0}
    s.text(p)
    return [float(y) for y in re.findall(r' dy="([-0-9.]+)"', s.parts[-1])]


def test_last_line_stays(monkeypatch):
    monkeypatch.delenv('RVT_TB_BOTGROW', raising=False)
    one = _dys('CONNECTION'); two = _dys('TYPICAL BOLTED MOMENT CONNECTION')
    assert len(one) == 1 and len(two) == 2
    assert abs(sum(two) - one[0]) < 1e-3          # baseline of the last line (first dy + pitch) = one-line baseline


def test_off_centres(monkeypatch):
    monkeypatch.setenv('RVT_TB_BOTGROW', '0')
    one = _dys('CONNECTION'); two = _dys('TYPICAL BOLTED MOMENT CONNECTION')
    assert len(two) == 2 and abs(sum(two) - one[0]) > 0.5
