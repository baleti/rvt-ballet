"""MEP plans show ducts / pipes above the cut plane up to the view range top (visibility.mep_above_cut)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.visibility import mep_above_cut

R = {'cut': 22.83, 'top': 32.17, 'plan_view_type': 1}
BB = [[0, 0, 29.0], [1, 1, 30.0]]          # a round duct at 29-30 ft (Snowdon HVAC L3)


def test_mechanical_plan_shows_duct_above_cut(monkeypatch):
    monkeypatch.delenv('RVT_MEP_ABOVE_CUT', raising=False)
    assert mep_above_cut({'kind': 'plan', 'discipline': 4, 'range': R}, -2008000, BB)


def test_not_in_architectural_plans_not_above_top_not_other_categories():
    assert not mep_above_cut({'kind': 'plan', 'discipline': 1, 'range': R}, -2008000, BB)             # Residential: equipment above the cut unlisted
    assert not mep_above_cut({'kind': 'plan', 'discipline': 4, 'range': R}, -2008000, [[0, 0, 33.0], [1, 1, 34.0]])
    assert not mep_above_cut({'kind': 'plan', 'discipline': 4, 'range': R}, -2000011, BB)             # walls
    assert not mep_above_cut({'kind': 'plan', 'discipline': 4, 'range': dict(R, plan_view_type=2)}, -2008000, BB)   # RCP
