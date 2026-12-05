"""explicit RTF sizes print exactly (svg.revit_pt exact=True): Revit 2022 / 2023 PDF rst_basic S001 title note \\fs143 prints 71.5 pt; type sizes
from 45 pt up keep the +0.5 pt (Snowdon / Commercial labels)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import revit_pt

MM = 25.4 / 72


def test_rtf_exact_half_point_not_bumped(monkeypatch):
    monkeypatch.delenv('RVT_PTSNAP', raising=False)
    assert abs(revit_pt(71.5 * MM, 'Arial', exact=True) / MM - 71.5) < 1e-9
    assert abs(revit_pt(71.5 * MM, 'Arial') / MM - 72.0) < 1e-9          # type size: unchanged rule
    assert abs(revit_pt(31.5 * MM, 'Arial', exact=True) / MM - 31.5) < 1e-9
