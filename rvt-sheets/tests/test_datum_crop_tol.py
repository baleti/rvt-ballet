from rvtsheets.datums import Datums


def test_grid_just_outside_crop_still_meets(monkeypatch):
    # Revit 2024 Snowdon P101: grid 8 at x 41.25 is drawn in the Block 37 plan whose crop ends at 41.242
    from rvtsheets import compose
    monkeypatch.setattr(compose, 'crop_rect_uv', lambda v: (-52.5187, -35.53, 41.242077837703896, 63.46))
    assert Datums._meets_crop({}, (41.25, 63.54), (41.25, -43.53))
    monkeypatch.setenv('RVT_DATUM_CROP_TOL', '0')
    assert not Datums._meets_crop({}, (41.25, 63.54), (41.25, -43.53))
    monkeypatch.setenv('RVT_DATUM_CROP_TOL', '0.02')
    assert not Datums._meets_crop({}, (41.30, 63.54), (41.30, -43.53))
