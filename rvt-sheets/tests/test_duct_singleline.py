"""ducts and duct fittings at coarse detail are single lines (Revit 2020 rme_basic E101 coarse riser sections; M601 duct sections)"""
import os, sys, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


class _F:
    def recs(self, c):
        if c == 'DuctFittingCenterLine':
            return [{'fields': {'m_OwnerId': 9, 'm_CenterCurves': [{'ptr': 1, 'obj': {'m_origin': [0, 0, 0], 'm_dirVec': [1, 0, 0], 'm_endParams': [0, 2]}}]}}]
        return []
    def eid(self, x): return x
    def rec(self, i, cls=None):
        if i == 5 and cls == 'RbsDuctCurve': return {'fields': {'m_pCurveDriver': {'ptr': 1, 'obj': {'m_pCrv': {'ptr': 1, 'obj': {'m_dirVec': [1, 0, 0]}}}}}}
        return None


def _d():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d.f = _F(); d.stats = collections.Counter()
    return d


def test_duct_fitting_centre_curves():
    T = np.array([[[0, -.5, 0], [2, -.5, 0], [2, .5, 1]]], float)
    E = _d().fitting_centerline(9, T, np.zeros(3), np.eye(3))
    assert E is not None and len(E) == 1 and np.allclose(E[0][:, 0], [0, 2])


def test_duct_axis_from_its_curve():
    T = np.array([[[0, -.5, 0], [4, -.5, 0], [4, .5, 1]], [[0, .5, 1], [0, -.5, 0], [4, .5, 1]]], float)
    E = _d().pipe_centerline(5, T, np.eye(3), cls='RbsDuctCurve')
    assert E is not None and np.allclose(sorted(E[0][:, 0]), [0, 4])
    assert viewdraw.DUCT_CAT == -2008000 and viewdraw.DUCT_FITTING_CAT == -2008010


def test_flex_duct_hermite_centre_line():
    """a quarter bend as a two-node Hermite spline: the samples start / end on the nodes and bow outwards"""
    class _FF(_F):
        def rec(self, i, cls=None):
            if cls == 'RbsFlexDuctCurve':
                return {'fields': {'m_pCurveDriver': {'ptr': 1, 'obj': {'m_pCrv': {'ptr': 1, 'obj': {'m_NodeArray': [
                    {'m_iParametr': 0.0, 'm_iPoint': [0, 0, 0], 'm_iTangent': [1, 0, 0]}, {'m_iParametr': 1.57, 'm_iPoint': [1, 1, 0], 'm_iTangent': [0, 1, 0]}]}}}}}}
            return None
    d = _d(); d.f = _FF()
    T = np.array([[[0, 0, 0], [1, 1, 0], [1, 0, 0.5]]], float)
    E = d.flex_centerline(3, T, np.zeros(3), np.eye(3))
    assert E is not None and len(E) == 12
    assert np.allclose(E[0][0][:2], [0, 0]) and np.allclose(E[-1][1][:2], [1, 1])
    mid = E[6][0][:2]; assert mid[0] > 0.6 and mid[1] < 0.4          # bows towards (1, 0) like the bend
    assert viewdraw.FLEX_DUCT_CAT == -2008020
