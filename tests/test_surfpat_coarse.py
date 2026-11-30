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
