"""Revit line pattern placement per curve (viewsvg.fit_dash), pinned to Revit 2024 PDF export measurements (Snowdon Structural S103, points)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewsvg import fit_dash

GRID = [36.0, 9.0, 9.0, 9.0]                          # 'Grid Line 1/2"'
DOUBLE = [27.0, 9.0, 9.0, 9.0, 9.0, 9.0]              # 'Double Dash 3/8"'


def ends(f, L):
    """first and last dash lengths drawn by a fit_dash result on a curve of length L"""
    if f[0] == 'array': arr = f[1]; return arr[0], arr[[i for i in range(len(arr)) if i % 2 == 0 and sum(arr[:i]) < L][-1]]
    arr, off = f[1], f[2]
    segs, pos, i, on = [], -off, 0, True
    while pos < L:
        a, b = pos, pos + arr[i % len(arr)]
        if on and b > 0: segs.append((max(a, 0), min(b, L)))
        pos = b; i += 1; on = not on
    return segs[0][1] - segs[0][0], segs[-1][1] - segs[-1][0]


def test_grid_ends_shorter_than_dash():
    f = fit_dash(GRID, 900.67); assert f[0] == 'offset'
    a, b = ends(f, 900.67); assert abs(a - 27.33) < 0.02 and abs(b - 27.34) < 0.02


def test_joist_ends_stretched_beyond_dash():
    f = fit_dash(DOUBLE, 122.23); assert f[0] == 'array'
    assert abs(f[1][0] - 38.61) < 0.02 and f[1][1:6] == [9.0] * 5 and abs(f[1][6] - 38.61) < 0.02


def test_short_curve_is_solid_and_dot_patterns_untouched():
    assert fit_dash(GRID, 20.0) == ('solid',)
    assert fit_dash([0.01, 3.0], 100.0) is None
    assert fit_dash(None, 100.0) is None
