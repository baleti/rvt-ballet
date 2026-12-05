"""Lines behind a transparent face in a shaded 3D view (synthetic): blended with the face's material colour, untouched in front of it."""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from rvtsheets import viewdraw as V


def test_revit_values():
    assert V.blend_rgb((183, 187, 185), 40.0, (0, 0, 0)) == [109, 112, 111]          # line, rst_basic 2022 S203
    assert V.blend_rgb((183, 187, 185), 40.0, (255, 255, 255)) == [211, 214, 213]    # fill over white, same PDF


def _run(w, t):
    vd = V.ViewDrawer.__new__(V.ViewDrawer); vd.stats = collections.Counter(); vd.materials = lambda: {7: {'color': [183, 187, 185]}}
    tri = np.array([[[0, 0, 5], [10, 0, 5], [10, 10, 5]], [[0, 0, 5], [10, 10, 5], [0, 10, 5]]], float)
    clipped = [(1, -2001300, tri, tri, 0, 0, {'transparency': t, '_frs': [7, 7]})]
    b = np.array([[[2, 5, w], [8, 5, w]]], float)
    pr = [{'t': 'line', 'pts': [[2, 5], [8, 5]], 'style': {'w': .18, 'rgb': [0, 0, 0], 'dash': None}, 'elem': 9, 'layer': 'symbolic', '_b': b}]
    return vd._blend_behind(pr, clipped, (0, 0, 10, 10), .05, .01)


def test_behind_is_blended_front_is_not():
    assert [p['style']['rgb'] for p in _run(0.0, 40)] == [[109, 112, 111]]
    assert [p['style']['rgb'] for p in _run(9.0, 40)] == [[0, 0, 0]]
    assert [p['style']['rgb'] for p in _run(0.0, None)] == [[0, 0, 0]]
