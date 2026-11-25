"""single-line plans: a vertical pipe is drawn as the rise / drop ring, 1/8" across on paper (Revit 2024 PDF Snowdon Plumbing P100)"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _d(direction):
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.f = types.SimpleNamespace(rec=lambda e, c=None: {'fields': {'m_pCurveDriver': {'m_pCrv': {'m_dirVec': direction}}}})
    d.stats = collections.Counter(); d._scale = 96
    return d


def _cyl(axis_z=True):
    th = np.linspace(0, 2 * np.pi, 9)[:-1]; r = 0.1
    ring = lambda h: [[5 + r * np.cos(t), 7 + r * np.sin(t), h] if axis_z else [h, 7 + r * np.cos(t), r * np.sin(t)] for t in th]
    return np.asarray(ring(0.0) + ring(10.0), float)


def test_vertical_pipe_ring():
    E = _d([0, 0, 1]).pipe_centerline(1, _cyl(), np.eye(3))
    assert E.shape == (24, 2, 3)
    rr = np.hypot(E[:, 0, 0] - 5, E[:, 0, 1] - 7)
    assert np.allclose(rr, 0.125 / 2 / 12 * 96) and np.allclose(E[:, :, 2], 10.1 + 1e-4, atol=1e-6)


def test_horizontal_pipe_line_and_switch():
    E = _d([1, 0, 0]).pipe_centerline(1, _cyl(axis_z=False), np.eye(3))
    assert E.shape == (1, 2, 3)
    os.environ['RVT_PIPE_RISEDROP'] = '0'
    try: assert _d([0, 0, 1]).pipe_centerline(1, _cyl(), np.eye(3)) is None
    finally: os.environ.pop('RVT_PIPE_RISEDROP')
