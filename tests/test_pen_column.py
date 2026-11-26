"""model pen widths at a scale between two pen-table columns: Revit takes the column nearest on a log scale (2023 rst_advanced S-1.0 'Plans
and Elevations' 1:96 plan prints pen 2 at 0.51 pt = the 1:100 column's 0.18 mm, not the 1:50 column's 0.25 mm)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.style import pen_mm

DOC = {'pens': {'model': {10: [1.0], 20: [2.0], 50: [5.0], 100: [10.0], 200: [20.0], 500: [50.0]}}}


def test_nearest_column_on_log_scale(monkeypatch):
    monkeypatch.setenv('RVT_PEN_COL', 'nearest')
    assert [pen_mm(DOC, 1, s) for s in (16, 48, 64, 96, 128, 192, 240)] == [2.0, 5.0, 5.0, 10.0, 10.0, 20.0, 20.0]
    assert pen_mm(DOC, 1, 100) == 10.0 and pen_mm(DOC, 1, 5) == 1.0 and pen_mm(DOC, 1, 1000) == 50.0


def test_floor_column_by_default(monkeypatch):
    monkeypatch.delenv('RVT_PEN_COL', raising=False)
    assert [pen_mm(DOC, 1, s) for s in (48, 96, 192)] == [2.0, 5.0, 10.0]
