"""Fill pattern families with a negative offset: line j sits at j * (offset, shift). Revit 2024 Snowdon S101 'Concrete' columns: the triangle
edges with negative offsets were slid along their lines, the triangles did not close."""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shapely.geometry import box
from rvtsheets import patterns


def _starts(offset, shift):
    pat = {'target': 1, 'grids': [{'angle': 0.0, 'origin': [0.0, 0.0], 'shift': shift, 'offset': offset, 'segments': [1.0, 9.0]}]}
    return sorted((round(a[1], 6), round(min(a[0], b[0]) % 10, 6)) for a, b in patterns.hatch(box(0, -5.5, 30, 5.5), pat, 1) if abs(abs(b[0] - a[0]) - 1) < 1e-6)


def test_negative_offset_keeps_stored_line_vector():
    for y, x in _starts(-2.0, 3.0):
        j = y / -2.0
        assert abs((x - 3.0 * j + 5) % 10 - 5) < 1e-6


def test_mirrored_pair_is_the_same_pattern():
    assert _starts(-2.0, 3.0) == _starts(2.0, -3.0) != _starts(2.0, 3.0)
