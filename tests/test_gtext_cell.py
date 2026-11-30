"""RVT_GTEXT_CELL: an imported CAD text's height is the font's cell height (ascent + descent, GDI positive lfHeight), not its 1.15 em line
height (2022 / 2023 rst_basic S204 imported table titles: Revit PDF 30.0 / 16.0 / 20.0 pt, the line-height rule printed 28.99 / 15.49 / 19.49)."""
import pytest
from rvtsheets.gfx import gtext_em, GTEXT_EM


def test_arial_cell(monkeypatch):
    monkeypatch.delenv('RVT_GTEXT_EM', raising=False); monkeypatch.delenv('RVT_GTEXT_CELL', raising=False)
    em = gtext_em('Arial')
    assert abs(em * 0.72 - 1.1172) < 0.002
    for ours, revit in ((28.99, 30.0), (15.49, 16.0), (19.49, 20.0)):          # printed sizes: old rule -> Revit's
        assert abs(ours * GTEXT_EM / em - revit) < 0.2


def test_switch_off(monkeypatch):
    monkeypatch.setenv('RVT_GTEXT_CELL', '0')
    assert gtext_em('Arial') == GTEXT_EM
