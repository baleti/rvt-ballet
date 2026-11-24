"""shaded plans show the model below the cut plane (shaded3d.plan_image clips at range['cut'] with _clip_attr)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.shaded3d import _clip_attr


def test_roof_above_cut_is_removed_floor_kept():
    floor = [[0, 0, 0.0], [10, 0, 0.0], [0, 10, 0.0]]; roof = [[0, 0, 12.0], [10, 0, 12.0], [0, 10, 12.0]]; wall = [[0, 0, 0.0], [10, 0, 0.0], [0, 0, 10.0]]
    T = np.array([floor, roof, wall], float); C = np.array([[230] * 3, [66] * 3, [128] * 3]); A = np.ones(3); K = np.array([-2000032, -2000035, -2000011])
    T2, C2, A2, K2 = _clip_attr(T, C, A, K, np.array([0.0, 0.0, 1.0]), 4.0)          # cut plane 4 ft
    assert -2000035 not in K2 and -2000032 in K2 and -2000011 in K2
    assert T2[:, :, 2].max() <= 4.0 + 1e-9 and len(T2) == len(C2) == len(A2) == len(K2)
