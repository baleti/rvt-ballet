# Revit 2022 / 2023 PDFs of rst_advanced S-2.x print the graphical column schedule title 5.35 pt (1.887 mm paper) right of the frame centre on
# every segment, whatever the frame width (RVT_GCS_TITLEDX, paper mm)
from rvtsheets import gcsched
from test_gcsched import _prims
from test_gcs_hiddenlev import _FT

FT = 304.8


def _title_dx(scale):
    out = gcsched.rebuild({}, _FT([]), {'id': 1, 'scale': scale}, _prims())
    fr = [q[0] for p in out if p['t'] == 'line' and p.get('part') == 'frame' for q in p['pts']]
    t = [p for p in out if p['t'] == 'text' and p['text'] == 'Sched']
    assert len(t) == 1
    return (t[0]['origin'][0] - (min(fr) + max(fr)) / 2) * FT / scale        # paper mm right of the frame centre


def test_title_right_of_centre(monkeypatch):
    monkeypatch.setenv('RVT_GCS_TITLE', '1'); monkeypatch.delenv('RVT_GCS_TITLEDX', raising=False)
    for sc in (100, 50):
        assert abs(_title_dx(sc) - 1.887) < 1e-6                                   # constant in paper space


def test_switch_off_centres(monkeypatch):
    monkeypatch.setenv('RVT_GCS_TITLE', '1'); monkeypatch.setenv('RVT_GCS_TITLEDX', '0')
    assert abs(_title_dx(100)) < 1e-6
