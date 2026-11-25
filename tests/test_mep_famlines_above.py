"""MEP plans: fittings between the cut plane and the view range top draw their single-line symbol (Revit 2024 PDF Snowdon Plumbing P100:
elbows/tees at medium detail are only symbolic curves, which the 'family lines above cut' rule dropped, leaving gaps in pipe runs)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _v(disc=8, pvt=1, kind='plan'):
    return {'kind': kind, 'discipline': disc, 'range': {'top': 20.0, 'plan_view_type': pvt}}


def test_mep_top_depth():
    O = np.array([0, 0, 5.0])
    assert viewdraw.mep_top_w(_v(), O, np.array([0, 0, 1.0])) == 15.0
    assert viewdraw.mep_top_w(_v(), O, np.array([0, 0, -1.0])) == -15.0
    assert viewdraw.mep_top_w(_v(disc=1), O, np.array([0, 0, 1.0])) is None          # architectural
    assert viewdraw.mep_top_w(_v(pvt=2), O, np.array([0, 0, 1.0])) is None           # ceiling plan
    os.environ['RVT_MEP_ABOVE_CUT'] = '0'
    try: assert viewdraw.mep_top_w(_v(), O, np.array([0, 0, 1.0])) is None
    finally: os.environ.pop('RVT_MEP_ABOVE_CUT')


def test_fitting_category_exempt():
    assert -2008049 in viewdraw.MEP_ABOVE_CUT_CATS


def test_fitting_ring_at_vertical_leg():
    """a tee whose branch drops: one 1/8" ring (paper) at the vertical leg; horizontal legs and repeated legs add nothing"""
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d._scale = 96
    leg = lambda o, v: {'obj': {'m_origin': o, 'm_dirVec': v, 'm_endParams': [0, 1]}}
    d._fcl = {7: [{'fields': {'m_CenterCurves': [leg([1, 2, 0], [1, 0, 0]), leg([3, 2, 0], [0, 0, -1]), leg([3, 2, -1], [0, 0, 1])]}}]}
    R = d.fitting_rings(7, np.zeros(3), np.eye(3))
    assert len(R) == 1
    P = np.asarray(R[0]); r = 0.125 / 2 / 12 * 96
    assert np.allclose(np.hypot(P[:, 0] - 3, P[:, 1] - 2), r)
    assert d.fitting_rings(8, np.zeros(3), np.eye(3)) == []
