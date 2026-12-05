"""RVT_WIRE_SEMICAP: an arc wire (m_bDrawCircularArc 1) is at most a half circle. With the control vertex far from a short chord the arc through
(a + 2 cv + c) / 4 became a near-full circle; Revit 2024 PDF Snowdon Electrical E204 prints the semicircle on the chord, on the vertex side
(5 wires, vertex 3 to 19 chords away: fitted r = chord / 2)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw

W = viewdraw.ViewDrawer.wire_points
FAR = {'m_rgPoints': [[0, 0, 0], [-5, 40, 0], [2, 0, 0]], 'm_bDrawCircularArc': 1}      # chord 2, vertex 40 away, off-axis


def test_far_vertex_gives_semicircle(monkeypatch):
    monkeypatch.delenv('RVT_WIRE_SEMICAP', raising=False); monkeypatch.setenv('RVT_WIRE_ARC_TANGENT', '0')
    P = W(FAR)
    assert np.allclose(P[0], [0, 0]) and np.allclose(P[-1], [2, 0])
    assert np.allclose(np.hypot(P[:, 0] - 1, P[:, 1]), 1, atol=1e-9)        # centre = chord midpoint, r = chord / 2
    assert P[:, 1].max() == np.max(P[:, 1]) and abs(P[:, 1].max() - 1) < 1e-6 and P[:, 1].min() > -1e-9      # on the vertex side


def test_flag_off_is_the_old_big_circle(monkeypatch):
    monkeypatch.setenv('RVT_WIRE_SEMICAP', '0'); monkeypatch.setenv('RVT_WIRE_ARC_TANGENT', '0')
    assert W(FAR)[:, 1].max() > 5


def test_shallow_arc_unchanged(monkeypatch):
    fl = {'m_rgPoints': [[0, 0, 0], [1, 1, 0], [2, 0, 0]], 'm_bDrawCircularArc': 1}     # apex (0 + 2 + 0) / 4 = 0.5 < chord / 2
    monkeypatch.setenv('RVT_WIRE_SEMICAP', '0'); a = W(fl)
    monkeypatch.setenv('RVT_WIRE_SEMICAP', '1'); b = W(fl)
    assert np.allclose(a, b) and abs(b[:, 1].max() - 0.5) < 1e-6
