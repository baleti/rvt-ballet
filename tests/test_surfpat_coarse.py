# RVT_SURFPAT_COARSE: sections at coarse detail print no material surface patterns (synthetic view dicts).
from rvtsheets.viewdraw import coarse_no_surfpat


def test_coarse_section_drops_surface_pattern(monkeypatch):
    monkeypatch.delenv('RVT_SURFPAT_COARSE', raising=False)
    assert coarse_no_surfpat({'kind': 'section', 'detail_level': 1}, {})
    assert coarse_no_surfpat({'kind': 'section', 'detail_level': 3}, {'detail_level': 1})


def test_fine_section_and_plans_keep_it(monkeypatch):
    monkeypatch.delenv('RVT_SURFPAT_COARSE', raising=False)
    assert not coarse_no_surfpat({'kind': 'section', 'detail_level': 3}, {})
    assert not coarse_no_surfpat({'kind': 'section'}, {})
    assert not coarse_no_surfpat({'kind': 'plan', 'detail_level': 1}, {})


def test_switch_off(monkeypatch):
    monkeypatch.setenv('RVT_SURFPAT_COARSE', '0')
    assert not coarse_no_surfpat({'kind': 'section', 'detail_level': 1}, {})


def test_draft_surfpat_3d(monkeypatch):
    from rvtsheets.viewdraw import draft_surfpat_skip_3d
    monkeypatch.delenv('RVT_SURFPAT_3D_DRAFT', raising=False)
    assert draft_surfpat_skip_3d({'target': 0}, '3d', 2022)
    assert draft_surfpat_skip_3d({}, '3d', 2024)
    assert not draft_surfpat_skip_3d({'target': 0}, '3d', 2020)     # Revit 2020 / 2021 image export prints the stipple
    assert not draft_surfpat_skip_3d({'target': 0}, '3d', None)
    assert not draft_surfpat_skip_3d({'target': 1}, '3d', 2022)     # model patterns stay
    assert not draft_surfpat_skip_3d({'target': 0}, 'plan', 2022)
    monkeypatch.setenv('RVT_SURFPAT_3D_DRAFT', '1')
    assert not draft_surfpat_skip_3d({'target': 0}, '3d', 2022)
    monkeypatch.setenv('RVT_SURFPAT_3D_DRAFT', '0')
    assert draft_surfpat_skip_3d({'target': 0}, '3d', 2020)


def test_coarse_elevation_keeps_pattern(monkeypatch):
    monkeypatch.delenv('RVT_SURFPAT_COARSE', raising=False); monkeypatch.delenv('RVT_SURFPAT_COARSE_ELEV', raising=False)
    v = {'kind': 'section', 'detail_level': 1}
    assert not coarse_no_surfpat(v, {}, 'InteriorElevArrow')       # 2020 Residential A-4: coarse elevations print the brick
    assert coarse_no_surfpat(v, {}, 'Section')
    assert coarse_no_surfpat(v, {}, None)
