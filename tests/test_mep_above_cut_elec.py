"""RVT_MEP_ABOVE_CUT_ELEC: an Electrical plan lists electrical equipment / fixtures between its cut plane and the top of its range."""
import importlib
import numpy as np
import rvtsheets.visibility as vis

V = {'kind': 'plan', 'discipline': 8, 'range': {'cut': -12.916666666666664, 'top': 0.0, 'bottom': -16.916666666666664, 'plan_view_type': 1}}
PANEL_BB = np.array([[66.464, -6.287, -12.177], [67.183, -5.198, -7.833]])      # 2024 Snowdon Electrical panel MB11 (1668942)


def test_panel_above_cut_listed(monkeypatch):
    monkeypatch.delenv('RVT_MEP_ABOVE_CUT_ELEC', raising=False)
    m = importlib.reload(vis)
    assert m.mep_above_cut(V, -2001040, PANEL_BB) and m.mep_above_cut(V, -2001060, PANEL_BB)
    assert not m.mep_above_cut(dict(V, discipline=1), -2001040, PANEL_BB)


def test_off(monkeypatch):
    monkeypatch.setenv('RVT_MEP_ABOVE_CUT_ELEC', '0')
    m = importlib.reload(vis)
    assert not m.mep_above_cut(V, -2001040, PANEL_BB)
    monkeypatch.delenv('RVT_MEP_ABOVE_CUT_ELEC')
    importlib.reload(vis)
