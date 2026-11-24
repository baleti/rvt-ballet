"""single-line pipes (coarse / medium plans) and MEP system type graphic overrides (Revit 2024 PDF, Snowdon Plumbing P100: green sanitary centre lines)"""
import os, sys, math, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import ViewDrawer
from rvtsheets.style import Resolver


class F:
    def __init__(self, recs): self.r = recs
    def rec(self, i, cls=None):
        r = self.r.get(i)
        if r is None or cls is None: return r
        return r if r['class'] == cls or (isinstance(cls, tuple) and r['class'] in cls) else None
    def recs(self, cls): return sorted((r for r in self.r.values() if r['class'] == cls), key=lambda r: r['id'])
    def eid(self, x): return x


def _cyl(a, b, r, n=16):
    """triangulated side of a cylinder from a to b (world = view here)"""
    a, b = np.asarray(a, float), np.asarray(b, float); d = (b - a) / np.linalg.norm(b - a)
    u = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0]); u /= np.linalg.norm(u); w = np.cross(d, u)
    ring = [r * (math.cos(t) * u + math.sin(t) * w) for t in np.linspace(0, 2 * math.pi, n, endpoint=False)]
    T = []
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        T += [[a + p, b + p, b + q], [a + p, b + q, a + q]]
    return np.array(T)


def _vd(recs, params=None):
    vd = ViewDrawer.__new__(ViewDrawer)
    vd.stats = collections.Counter(); vd.f = F(recs)
    vd.fe = type('FE', (), {'params': lambda self: params or {}})()
    return vd


def test_pipe_centerline_on_top_of_body():
    rec = {'id': 5, 'class': 'RbsPipeCurve', 'fields': {'m_pCurveDriver': {'m_pCrv': {'m_dirVec': [1.0, 0, 0], 'm_origin': [0, 0, 0], 'm_endParams': [0, 10]}}}}
    vd = _vd({5: rec})
    T = _cyl([0, 2, -3], [10, 2, -3], 0.25)
    E = vd.pipe_centerline(5, T, np.eye(3))
    assert E.shape == (1, 2, 3)
    a, b = sorted(E[0].tolist())
    assert np.allclose(a[:2], [0, 2], atol=1e-9) and np.allclose(b[:2], [10, 2], atol=1e-9)
    assert abs(a[2] - (-3 + 0.25)) < 1e-3                 # on the body's top: the body (still an occluder elsewhere) does not hide its own line


def test_vertical_pipe_has_no_plan_line():
    rec = {'id': 5, 'class': 'RbsPipeCurve', 'fields': {'m_pCurveDriver': {'m_pCrv': {'m_dirVec': [0, 0, 1.0]}}}}
    assert _vd({5: rec}).pipe_centerline(5, _cyl([0, 0, 0], [0, 0, 5], 0.2), np.eye(3)) is None


def test_fitting_centerline_arc_and_line():
    fcl = {'id': 9, 'class': 'PipeFittingCenterLine', 'fields': {'m_OwnerId': 7, 'm_CenterCurves': [
        {'m_center': [0, 0, 0], 'm_radius': 1.0, 'm_xVec': [1, 0, 0], 'm_yVec': [0, 1, 0], 'm_endParams': [0, math.pi / 2]},
        {'m_origin': [1, 0, 0], 'm_dirVec': [0, -1, 0], 'm_endParams': [0, 0.5]}]}}
    vd = _vd({9: fcl})
    T = np.array([[[0, 0, -0.3], [1, 0, 0.3], [0, 1, 0.3]]], float)
    E = vd.fitting_centerline(7, T, np.zeros(3), np.eye(3))
    pts = E.reshape(-1, 3)
    assert np.allclose(np.hypot(pts[:-2, 0], pts[:-2, 1]), 1.0)          # arc points on the radius
    assert np.allclose(E[-1][:, :2], [[1, 0], [1, -0.5]])                  # the straight piece
    assert np.allclose(E[:, :, 2], 0.3 + 1e-4)                             # on the fitting body's top
    assert vd.fitting_centerline(8, T, np.zeros(3), np.eye(3)) is None


def test_system_type_override_colour():
    pst = {'id': 712047, 'class': 'RbsPipingSystemType', 'fields': {'m_oSystemOverrides': {'m_oOverrideGraphicSettings': {'m_oProjPenColor': {'m_color': 65280}}}}}
    vd = _vd({712047: pst}, {5: {'params': {'System Type|ElementId': 712047}}, 6: {'params': {}}})
    vd.dec = type('D', (), {'ogs': lambda self, o: {'proj_color': [o['m_oProjPenColor']['m_color'] & 255, (o['m_oProjPenColor']['m_color'] >> 8) & 255, o['m_oProjPenColor']['m_color'] >> 16]}})()
    assert vd.system_override(5, -2008044) == {'proj_color': [0, 255, 0]}       # Sanitary: green
    assert vd.system_override(6, -2008044) is None and vd.system_override(5, -2000011) is None      # no system / not an MEP category


def test_override_precedence_system_below_filters():
    r = Resolver.__new__(Resolver)
    r.cat_ov = {-2008044: {'proj_color': [1, 1, 1], 'proj_weight': 3}}; r.el_ov = {}
    r._cat = lambda cid: {}
    o = r.overrides(5, -2008044, [{'proj_color': [9, 9, 9]}], None, {'proj_color': [0, 255, 0], 'halftone': True})
    assert o['proj_color'] == [9, 9, 9] and o['halftone'] and o['proj_weight'] == 3
    o = r.overrides(5, -2008044, [], None, {'proj_color': [0, 255, 0]})
    assert o['proj_color'] == [0, 255, 0]
