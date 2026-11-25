"""spline wires (m_bDrawCircularArc 0, 3+ points): the stored points are the control polygon of a clamped B-spline (degree <= 3), not a
polyline (Revit 2024 PDF Snowdon Electrical E202 home runs; E202 P .833 -> .841, E201 .831 -> .838, rme_basic 2022/2023 E201 +.004)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def test_bspline_basics():
    q = viewdraw._bspline([[0, 0], [1, 1], [2, 0]], 2, 4)
    assert np.allclose(q[0], [0, 0]) and np.allclose(q[-1], [2, 0]) and np.allclose(q[2], [1, 0.5])      # quadratic Bezier midpoint
    q = viewdraw._bspline([[0, 0], [1, 2], [2, 2], [3, 0]], 3, 30)
    assert np.allclose(q[0], [0, 0]) and np.allclose(q[-1], [3, 0]) and q[:, 1].max() < 2


def test_wire_points_spline_vs_arc(monkeypatch):
    W = viewdraw.ViewDrawer.wire_points
    fl = {'m_rgPoints': [[0, 0, 0], [1, 1, 0], [2, 1, 0], [3, 0, 0]], 'm_bDrawCircularArc': 0}
    P = W(fl); assert len(P) > 4 and np.allclose(P[0], [0, 0]) and np.allclose(P[-1], [3, 0])
    assert not any(np.allclose(p, [1, 1]) for p in P)                     # inner vertices are control points, not on the curve
    monkeypatch.setenv('RVT_WIRE_SPLINE_DEG', '0')
    assert len(W(fl)) == 4                                                # switch off: the polyline
    assert len(W({'m_rgPoints': [[0, 0, 0], [3, 0, 0]], 'm_bDrawCircularArc': 0})) == 2
