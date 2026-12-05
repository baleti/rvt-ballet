"""3D view section box clip in view coordinates (viewdraw._clip_section_box_view): Revit shows only what lies inside the box"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import _clip_section_box_view


def _box(on=True):
    # box around the origin: -1 <= x, y, z <= 1 (bounds stored as [hi, lo] per axis like ModelClipBox m_boundOffset)
    return {'on': on, 'origin': [0, 0, 0], 'basis': [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 'bounds': [[1, -1], [1, -1], [1, -1]]}


def test_long_triangle_is_cut_at_the_box_in_a_rotated_view():
    # an isometric-like view frame: rows = right, up, toward the viewer (orthonormal), origin away from the box
    r = np.array([1, -1, 0]) / np.sqrt(2); z = np.array([1, 1, 1]) / np.sqrt(3); u = np.cross(z, r)
    Mv = np.stack([r, u, z]); O = np.array([5.0, -3.0, 2.0])
    tri = np.array([[[-10, -0.1, 0], [10, -0.1, 0], [10, 0.1, 0]]], float)             # a 20 ft duct-like sliver through the box
    T = _clip_section_box_view((tri - O) @ Mv.T, _box(), O, Mv)
    world = T.reshape(-1, 3) @ Mv + O
    assert len(T) and np.abs(world).max() <= 1 + 1e-6 and world[:, 0].max() > 0.99 and world[:, 0].min() < -0.99


def test_box_off_keeps_everything():
    tri = np.array([[[-10, 0, 0], [10, 0, 0], [10, 1, 0]]], float)
    assert np.array_equal(_clip_section_box_view(tri, _box(False), np.zeros(3), np.eye(3)), tri)
