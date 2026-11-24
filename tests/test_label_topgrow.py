"""a top-aligned title block label wrapped past its one-line box grows downward (Revit 2024 PDF Snowdon Plumbing P106 'PLAN - ROOF' / 'SANITARY')"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import SVG


def _first_y(text):
    s = SVG((0, 0, 4, 2))
    p = {'t': 'text', 'text': text, 'origin': [3.2, 0.44, 0.0], 'x': [1, 0, 0], 'size': 0.03125, 'font': 'Trebuchet MS', 'halign': 1, 'valign': 0,
         'anchor': True, 'box': [0.3916, 0.05535], 'label': True, 'width_scale': 1.0}
    s.text(p)
    part = s.parts[-1]
    return part, [float(y) for y in re.findall(r' dy="([-0-9.]+)"', part)[:1]]


def test_first_line_stays():
    one, y1 = _first_y('PLAN')
    two, y2 = _first_y('PLAN - ROOF SANITARY')
    assert two.count('<tspan') >= 2 and y1 and y2 and abs(y1[0] - y2[0]) < 1e-6
