"""conduits and conduit fittings at coarse / medium detail are single centre lines in plans, sections and 3D views
(Revit 2024 PDF Snowdon Electrical E000 coarse 3D: 530 conduits drawn as lines; their smooth cylinder bodies have only end-ring edges)"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


class _F:
    def rec(self, eid, cls=None):
        if eid == 1 and cls == 'RbsConduitCurve': return {'fields': {'m_pCurveDriver': {'ptr': 1, 'obj': {'m_pCrv': {'ptr': 2, 'obj': {'m_dirVec': [1.0, 0.0, 0.0]}}}}}}
        return None
    def recs(self, cls):
        if cls == 'ConduitFittingCenterLine':
            return [{'fields': {'m_OwnerId': 2, 'm_CenterCurves': [{'m_origin': [0.0, 0.0, 0.0], 'm_dirVec': [0.0, 1.0, 0.0], 'm_endParams': [0.0, 2.0]}]}}]
        return []
    def eid(self, x): return x


def _drawer():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d.f = _F(); d.stats = collections.Counter()
    return d


def test_conduit_centerline():
    # a 10 ft conduit body of radius 0.05 along x (two long triangles are enough for the extent)
    T2 = np.array([[[0, -0.05, 0], [10, -0.05, 0], [10, 0.05, 0]], [[0, 0, -0.05], [10, 0, 0.05], [0, 0, 0.05]]], float)
    E = _drawer().pipe_centerline(1, T2, np.eye(3), cls='RbsConduitCurve')
    assert E is not None and E.shape == (1, 2, 3)
    assert abs(E[0, 0, 0]) < 1e-9 and abs(E[0, 1, 0] - 10) < 1e-9 and E[0, 0, 2] > 0.04       # along the axis, on top of the body
    assert _drawer().pipe_centerline(1, T2, np.eye(3)) is None                                  # not a pipe


def test_conduit_fitting_centerline():
    T2 = np.zeros((1, 3, 3)); T2[0, :, 2] = 0.1
    E = _drawer().fitting_centerline(2, T2, np.zeros(3), np.eye(3))
    assert E is not None and len(E) == 1 and abs(E[0, 1, 1] - 2.0) < 1e-9


def test_categories():
    assert (viewdraw.CONDUIT_CAT, viewdraw.CONDUIT_FITTING_CAT) == (-2008132, -2008128)
