"""RVT_DIM_RCPLEVEL: a reflected ceiling plan keeps dimensions drawn on its cut level's plane (below the cut = range bottom)."""
from rvtsheets.visibility import dim_floor_z

# 2024 Snowdon Electrical 'L0 - Lighting - Parking' (E200): level -16.92, cut offset 3.5, bottom = cut
RCP = {'offsets': [3.5, 0.0, 3.5, 0.0, 0.0], 'cut': -13.416666666666664, 'top': 0.0, 'bottom': -13.416666666666664, 'depth': 0.0, 'plan_view_type': 2}
DIM_Z = -16.916666666666664


def test_rcp_keeps_level_plane_dims(monkeypatch):
    monkeypatch.delenv('RVT_DIM_RCPLEVEL', raising=False)
    assert not DIM_Z < dim_floor_z(RCP) - 0.5


def test_off_and_floor_plan(monkeypatch):
    fp = dict(RCP, plan_view_type=1, bottom=-16.92)
    assert dim_floor_z(fp) == -16.92
    assert dim_floor_z({'cut': 1.0}) is None
    monkeypatch.setenv('RVT_DIM_RCPLEVEL', '0')
    assert DIM_Z < dim_floor_z(RCP) - 0.5
