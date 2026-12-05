"""Arial line pitch without a stored text height = GDI cell height 1.1172 em (svg.line_pitch): Revit 2022 / 2023 PDF viewport titles 24 pt
print a 26.81 pt pitch (ours 1.15 em: 27.59)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import line_pitch


def test_arial_cell_pitch(monkeypatch):
    for k in ('RVT_ARIAL_WINPITCH', 'RVT_LINE_PITCH'): monkeypatch.delenv(k, raising=False)
    assert abs(line_pitch('Arial') * 24 - 26.81) < 0.01
    assert line_pitch('Trebuchet MS') == 1.26
    assert line_pitch(None) == 1.15
    monkeypatch.setenv('RVT_ARIAL_WINPITCH', '0')
    assert line_pitch('Arial') == 1.15
