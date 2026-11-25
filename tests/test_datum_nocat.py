from rvtsheets.viewdraw import datum_cat


def test_uncategorised_level_takes_class_category(monkeypatch):
    # rst_basic 'Level 1' (id 311) has a header with category -1 and no type; Revit's S205 PDF draws it in the column schedule
    monkeypatch.setenv('RVT_DATUM_NOCAT', '1')
    assert datum_cat({'cls': 'Level', 'cat': -1, 'type': False}) == -2000240
    assert datum_cat({'cls': 'Grid', 'cat': None, 'type': False}) == -2000220
    assert datum_cat({'cls': 'Level', 'cat': -2000240, 'type': True}) == -2000240
    assert datum_cat({'cls': 'Wall', 'cat': -1}) == -1
    monkeypatch.setenv('RVT_DATUM_NOCAT', '0')
    assert datum_cat({'cls': 'Level', 'cat': -1, 'type': False}) == -1
