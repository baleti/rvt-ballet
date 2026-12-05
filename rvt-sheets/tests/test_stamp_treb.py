"""Date/Time Stamp label in Trebuchet MS 1/8" prints 13.5 pt (empirical, 60 / 60 Snowdon stamps); other fonts / sizes keep the type size"""
from rvtsheets.sheet import stamp_enlarged, STAMP_TREB_K


def test_trebuchet_eighth_only(monkeypatch):
    monkeypatch.delenv('RVT_STAMP_TREB', raising=False)
    assert stamp_enlarged({'font': 'Trebuchet MS', 'size': 0.125 / 12})
    assert not stamp_enlarged({'font': 'Arial', 'size': 0.125 / 12})
    assert not stamp_enlarged({'font': 'Trebuchet MS', 'size': 3 / 25.4 / 12})
    assert abs(STAMP_TREB_K - 1.08) < 1e-9
    monkeypatch.setenv('RVT_STAMP_TREB', '0')
    assert not stamp_enlarged({'font': 'Trebuchet MS', 'size': 0.125 / 12})
