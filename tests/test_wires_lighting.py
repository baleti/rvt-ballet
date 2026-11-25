"""electrical plans: wires drawn as their arc (RbsWireCurve m_rgPoints: start, control vertex, end) and ceiling lighting fixtures above the cut shown
in MEP-discipline plans only (Revit 2022 PDF rme_basic E201 'Level 2 - Lighting Plan': words 92 -> 222 of 267)"""
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import ViewDrawer
from rvtsheets.visibility import mep_above_cut


def test_wire_arc_passes_halfway_to_control_vertex():
    fl = {'m_rgPoints': [[[0.0, 0.0, 1.6]], [[5.0, 4.0, 0.0]], [[10.0, 0.0, 1.6]]], 'm_bDrawCircularArc': 1}
    P = ViewDrawer.wire_points(fl)
    assert np.allclose(P[0], [0, 0]) and np.allclose(P[-1], [10, 0])
    assert abs(P[:, 1].max() - 2.0) < 1e-3                     # apex at (A + 2C + B) / 4: y = 2, not the control vertex's 4
    o = np.array([5.0, (4 - 25) / 4.0]); r = np.linalg.norm(P - o, axis=1)
    assert np.allclose(r, r[0])                                 # a circular arc


def test_wire_polyline_when_not_arc(monkeypatch):
    fl = {'m_rgPoints': [[0, 0, 0], [5, 4, 0], [10, 0, 0]], 'm_bDrawCircularArc': 0}
    P = ViewDrawer.wire_points(fl)                     # spline wire: quadratic through the ends, control vertex off the curve (test_wire_spline)
    assert np.allclose(P[0], [0, 0]) and np.allclose(P[-1], [10, 0]) and np.allclose(P[len(P) // 2], [5, 2])
    monkeypatch.setenv('RVT_WIRE_SPLINE_DEG', '0')
    assert np.allclose(ViewDrawer.wire_points(fl), [[0, 0], [5, 4], [10, 0]])
    assert ViewDrawer.wire_points({'m_rgPoints': [[1, 2, 3]]}) is None


def test_lighting_above_cut_only_in_mep_plans():
    rng = {'cut': 16.4, 'top': 23.95, 'plan_view_type': 1}
    bb = ([0, 0, 18.0], [1, 1, 19.0])
    assert mep_above_cut({'kind': 'plan', 'discipline': 8, 'range': rng}, -2001120, bb)
    assert not mep_above_cut({'kind': 'plan', 'discipline': 1, 'range': rng}, -2001120, bb)        # architectural plan: unlisted (Residential)
    assert not mep_above_cut({'kind': 'plan', 'discipline': 8, 'range': rng}, -2001120, ([0, 0, 24.5], [1, 1, 25.0]))      # above the range top
