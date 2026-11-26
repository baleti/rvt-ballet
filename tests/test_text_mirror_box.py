from rvtsheets.viewdraw import mirror_box_shift


def _q(x, y):
    return {'t': 'text', 'text': 'GFCI', 'rtf': {'fs': 19}, 'origin': [10.0, 5.0], 'x': x, 'y': y, 'box': [2.54, 1.21]}


def test_mirrored_frame_moves_box_to_stored_y_side():
    # 2024 Snowdon E106 GFCI: x (1, 0), y (0, -1) in view coordinates; Revit's text sits one box height above the stored origin
    q = _q([1.0, 0.0], [0.0, -1.0])
    assert mirror_box_shift(q)
    assert abs(q['origin'][0] - 10.0) < 1e-9 and abs(q['origin'][1] - 6.21) < 1e-9


def test_upright_frame_unchanged(monkeypatch):
    q = _q([1.0, 0.0], [0.0, 1.0])
    assert not mirror_box_shift(q) and q['origin'] == [10.0, 5.0]
    q = _q([1.0, 0.0], [0.0, -1.0]); monkeypatch.setenv('RVT_TEXT_MIRROR_BOX', '0')
    assert not mirror_box_shift(q) and q['origin'] == [10.0, 5.0]
