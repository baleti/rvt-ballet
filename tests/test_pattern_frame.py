"""model surface patterns on faces parallel to the view use the element's FaceCell m_PatternPositionMap frame (m_3x3 COLUMNS = pattern
x / y / z axes, m_or origin): 2021 Technical school A1 floor 156686 (90 deg aligned pattern) P .818 -> .848, R .843 -> .877; rows: .759 / .774"""
import os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import ViewDrawer

ROT = [[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]


def _vd(m3, org=(38.4, 11.9, 0.0)):
    vd = ViewDrawer.__new__(ViewDrawer)
    cells = [{'obj': {'m_PatternPositionMap': [{'first': 1, 'second': {'m_3x3': m3, 'm_or': list(org)}}]}}]
    vd.f = types.SimpleNamespace(rec=lambda eid: {'fields': {'m_cellList': {'obj': {'m_cells': cells}}}})
    vd._O_view = np.array([10.0, 0.0, 0.0]); vd._Mv_view = np.eye(3)      # plan, view origin at x = 10
    return vd


def test_columns_are_axes():
    A, o = _vd(ROT)._pattern_frame_uv(7)
    assert np.allclose(A[:, 0], [0, -1]) and np.allclose(A[:, 1], [1, 0])     # pattern x axis = column 0 = world -y
    assert np.allclose(o, [28.4, 11.9])


def test_identity_and_switch(monkeypatch):
    assert _vd(np.eye(3).tolist(), (0, 0, 0))._pattern_frame_uv(7) is None
    monkeypatch.setenv('RVT_PAT_TRF', '0')
    assert _vd(ROT)._pattern_frame_uv(7) is None


def test_face_not_parallel_to_view():
    side = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]     # z axis horizontal: a wall face, not this plan's floor
    assert _vd(side)._pattern_frame_uv(7) is None
