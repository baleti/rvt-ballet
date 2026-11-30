"""sketch stair Up / Down text one tread inside the end riser (Revit 2022 / 2023 PDF rme_basic E201 / E301 'AUF' / 'AB')"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import legacy_riser2


def _r(y):
    return {'m_pRiserCurve': {'obj': {'m_origin': [0.0, y, 0.0], 'm_dirVec': [-1.0, 0.0, 0.0], 'm_endParams': [0.0, 5.0]}}}


def test_second_riser():
    risers = [_r(52.65 - 0.896 * i) for i in range(5)]
    assert np.allclose(legacy_riser2(risers, True), [-2.5, 52.65 - 0.896, 0])
    assert np.allclose(legacy_riser2(risers, False), [-2.5, 52.65 - 0.896 * 3, 0])
    assert legacy_riser2(risers[:2], True) is None and legacy_riser2(None, True) is None
