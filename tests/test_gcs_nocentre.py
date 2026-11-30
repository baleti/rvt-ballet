from rvtsheets import gcsched


def _ln(x0, x1): return {'t': 'line', 'pts': [[x0, 0.0], [x1, 1.0]]}


def test_narrow_centre_line_dropped_inside_box():
    ps = [_ln(0.5, 0.5), _ln(0.0, 1.0), {'t': 'text', 'text': 'x'}]
    out = gcsched.drop_centre_lines(ps, 1.0)
    assert _ln(0.5, 0.5) not in out                  # 1 px centre line of a 450 concrete cell: not in Revit's PDF
    assert _ln(0.0, 1.0) in out and len(out) == 2    # full-width outline and non-geometry items stay


def test_quarter_width_kept():
    assert gcsched.drop_centre_lines([_ln(0.0, 0.25)], 1.0) == [_ln(0.0, 0.25)]


def test_zero_width_only():
    assert gcsched.zero_width_only([0.5, 0.5, 0.5])          # lone centre line (2023 S-2.6 lower steel storey): Revit draws the box
    assert not gcsched.zero_width_only([0.0, 1.0])            # real outline: unchanged
    assert not gcsched.zero_width_only([])                    # no stored lines: handled by RVT_GCS_BOXONLY


def test_heavy_stick():
    v = {'t': 'line', 'pts': [[0.5, 0.0], [0.5, 1.0]], 'style': {'w': 0.7}}
    assert gcsched.heavy_stick([v], [])                                   # UC356 upper storey: label moves left of the member
    assert not gcsched.heavy_stick([v], [None])                           # boxed member: label centred
    assert not gcsched.heavy_stick([dict(v, style={'w': 0.1})], [])       # thin 450 / 750 member: centred


def test_keeps_pen():
    v = {'t': 'line', 'pts': [[0.5, 0.0], [0.5, 1.0]], 'style': {'w': 0.7}}
    cap = {'t': 'line', 'pts': [[0.3, 1.0], [0.7, 1.0]], 'style': {'w': 0.7}}
    assert gcsched.keeps_pen(v, [])              # UC stick: Revit prints its 0.7 mm pen (1.98 pt)
    assert not gcsched.keeps_pen(cap, [])        # flange cap: thin in Revit
    assert not gcsched.keeps_pen(v, [None])      # boxed member: thin
