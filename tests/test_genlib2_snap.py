"""c1x-rvtadd: RVT_SNAP opt-in snapping of 10-digit-rounded fitted doubles (floor ADD). Synthetic values only; skipped when the write-lab is absent."""
import os, sys, pytest
WL = os.path.expanduser('~/rvt-research/write-lab')
if not os.path.isdir(WL): pytest.skip('write-lab not present', allow_module_level=True)
sys.path.insert(0, WL)
import genlib2

def test_snap_off_by_default(monkeypatch):
    monkeypatch.delenv('RVT_SNAP', raising=False)
    assert genlib2._snap(6.666666666999999) == 6.666666666999999

def test_snap_on_snaps_near_rational_only(monkeypatch):
    monkeypatch.setenv('RVT_SNAP', '1')
    assert genlib2._snap(6.666666666999999) == 20 / 3
    assert genlib2._snap(1.5000000004) == 1.5
    assert genlib2._snap(1.2345678) == 1.2345678      # not near a small rational: untouched
    assert genlib2._snap(0.25) == 0.25
