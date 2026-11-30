"""shaded images leave out coarse ducts / duct fittings / flex ducts, which viewdraw draws as single lines (shaded3d.shade_skip_singleline,
RVT_SHADE_DUCT_SINGLE); Revit 2022 PDF rme_basic E101 'Power Riser - North': duct strips print white, ours were grey 176"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.shaded3d import shade_skip_singleline

DUCT, DUCT_FITTING, FLEX_DUCT, PIPE, WALL = -2008000, -2008010, -2008020, -2008044, -2000011


def test_coarse_ducts_skipped(monkeypatch):
    monkeypatch.delenv('RVT_SHADE_DUCT_SINGLE', raising=False)     # default on
    monkeypatch.delenv('RVT_DUCT_SINGLELINE', raising=False)
    for c in (DUCT, DUCT_FITTING, FLEX_DUCT): assert shade_skip_singleline(c, 1)


def test_kept_otherwise(monkeypatch):
    monkeypatch.setenv('RVT_SHADE_DUCT_SINGLE', '1'); monkeypatch.delenv('RVT_DUCT_SINGLELINE', raising=False)
    assert not shade_skip_singleline(DUCT, 2) and not shade_skip_singleline(DUCT, 3) and not shade_skip_singleline(DUCT, None)   # medium / fine: double-line bodies
    assert not shade_skip_singleline(PIPE, 1) and not shade_skip_singleline(WALL, 1)
    monkeypatch.setenv('RVT_DUCT_SINGLELINE', '0'); assert not shade_skip_singleline(DUCT, 1)
    monkeypatch.setenv('RVT_DUCT_SINGLELINE', '1'); monkeypatch.setenv('RVT_SHADE_DUCT_SINGLE', '0'); assert not shade_skip_singleline(DUCT, 1)
