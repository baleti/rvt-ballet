"""Line-width defaults proven with tools/stroke_compare.py on Revit's own PDFs (synthetic pen table here)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import style, viewsvg, patterns

DOC = {'pens': {'model': {'96': [.0762, .127], '192': [.0762, .0762]}, 'annotation': [.1, .18]}}


def test_off_table_scale_uses_a_table_column():
    assert style.pen_mm(DOC, 2, 128) == .127          # Snowdon Structural 1:128 prints 0.36 pt


def test_table_scales_and_ends_unchanged():
    assert [style.pen_mm(DOC, 2, s) for s in (50, 96, 192, 400)] == [.127, .127, .0762, .0762]


def test_view_floor_and_dot_length():
    assert abs(viewsvg.VIEW_MIN_W - 25.4 / 300) < 1e-9
    assert abs(patterns.DOT_MM - .95 * 25.4 / 72) < 1e-9


def test_hatch_lines_use_pen_1():
    from rvtsheets.viewdraw import _hatch_w
    assert _hatch_w(DOC, 96) == .0762
