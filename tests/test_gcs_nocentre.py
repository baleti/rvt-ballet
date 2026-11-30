from rvtsheets import gcsched


def _ln(x0, x1): return {'t': 'line', 'pts': [[x0, 0.0], [x1, 1.0]]}


def test_narrow_centre_line_dropped_inside_box():
    ps = [_ln(0.5, 0.5), _ln(0.0, 1.0), {'t': 'text', 'text': 'x'}]
    out = gcsched.drop_centre_lines(ps, 1.0)
    assert _ln(0.5, 0.5) not in out                  # 1 px centre line of a 450 concrete cell: not in Revit's PDF
    assert _ln(0.0, 1.0) in out and len(out) == 2    # full-width outline and non-geometry items stay


def test_quarter_width_kept():
    assert gcsched.drop_centre_lines([_ln(0.0, 0.25)], 1.0) == [_ln(0.0, 0.25)]
