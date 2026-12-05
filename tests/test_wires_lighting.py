"""electrical plans: wires drawn as their arc (RbsWireCurve m_rgPoints: start, control vertex, end) and ceiling lighting fixtures above the cut shown
in MEP-discipline plans only (Revit 2022 PDF rme_basic E201 'Level 2 - Lighting Plan': words 92 -> 222 of 267)"""
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import ViewDrawer
from rvtsheets.visibility import mep_above_cut


def test_wire_arc_tangent_to_control_lines(monkeypatch):
    # the stored middle point is where the arc's end tangents meet: sagitta = (c/2) tan(atan(h / (c/2)) / 2). Revit 2024 PDF Snowdon Electrical
    # E204, 26 arc wires matched by end points (h / (c/2) 0.61 .. 15.7): mean sagitta error 0.012 mm of paper; the old 'halfway' rule 7.8 mm
    fl = {'m_rgPoints': [[[0.0, 0.0, 1.6]], [[5.0, 4.0, 0.0]], [[10.0, 0.0, 1.6]]], 'm_bDrawCircularArc': 1}
    P = ViewDrawer.wire_points(fl)
    assert np.allclose(P[0], [0, 0]) and np.allclose(P[-1], [10, 0])
    assert abs(P[:, 1].max() - 2.0) < 1e-3                       # h/(c/2) 0.8 < RVT_WIRE_ARC_TANGENT_MIN 1.0: 'halfway' (rme_basic E201 wires)
    monkeypatch.setenv('RVT_WIRE_ARC_TANGENT_MIN', '0')
    P = ViewDrawer.wire_points(fl)
    assert abs(P[:, 1].max() - 5 * np.tan(np.arctan(0.8) / 2)) < 1e-3          # 1.754 with the tangent rule for every bulge
    monkeypatch.delenv('RVT_WIRE_ARC_TANGENT_MIN')
    d = np.diff(P, axis=0); t0 = d[0] / np.linalg.norm(d[0])
    assert abs(t0 @ (np.array([5.0, 4.0]) / np.linalg.norm([5.0, 4.0])) - 1) < 2e-3   # leaves A towards the control vertex
    # E204 wire 1686894: chord 2.125 ft, control vertex 15.69 ft off: Revit's arc bulges 0.996 ft, not 7.85 ft (a loop on paper)
    fl = {'m_rgPoints': [[[50.125, 19.6979, 0]], [[51.1875, 4.0067, 0]], [[52.25, 19.6979, 0]]], 'm_bDrawCircularArc': 1}
    P = ViewDrawer.wire_points(fl)
    assert abs((19.6979 - P[:, 1].min()) - 1.0625 * 0.938) < 0.01
    monkeypatch.setenv('RVT_WIRE_ARC_TANGENT', '0')
    assert abs((19.6979 - ViewDrawer.wire_points(fl)[:, 1].min()) - 1.0625) < 0.01   # without it: RVT_WIRE_SEMICAP half circle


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
