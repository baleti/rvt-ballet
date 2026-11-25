"""MEP discipline views: floors / ceilings / roofs show no coarse scale fill (Revit 2023 PDF rme_basic E101 / E301 Electrical coarse sections)"""
import os, sys, collections, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _d(disc):
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.stats = collections.Counter(); d._cur_disc = disc
    d.vis = types.SimpleNamespace(info=types.SimpleNamespace(info={}))
    d._compound_of = lambda e: {'m_coarseScaleFillPatternElemId': 3, 'm_coarseScaleFillColor': 0}
    d.f = types.SimpleNamespace(eid=lambda v: v)
    d.type_params = lambda e: None
    return d


def test_floor_coarse_fill_off_in_electrical(monkeypatch):
    monkeypatch.delenv('RVT_MEP_NO_COARSE', raising=False)
    assert _d(8).cut_fill(1, -2000032, None, {}, 1) is None
    assert _d(1).cut_fill(1, -2000032, None, {}, 1)['pattern'] == 3          # architectural view keeps it
    assert _d(8).cut_fill(1, -2000011, None, {}, 1)['pattern'] == 3          # walls keep it
    monkeypatch.setenv('RVT_MEP_NO_COARSE', '0'); assert _d(8).cut_fill(1, -2000032, None, {}, 1)['pattern'] == 3
