"""scene.edge_arc_uv + Walker._fills_from_faces: a curved B-rep edge of a 2D family's filled / masking region is stored as sample points only
(a 90 degree bend: first, 3 interior, last = 22.5 degree chords). Revit prints the true arc; the face loops were built from one chord per edge,
so bent rebar fills had chamfered corners and a break line's mask had a straight top hiding the bar ends (2026 Snowdon Structural S600)."""
import math
import numpy as np
from rvtsheets import scene, gfx


def quarter(n_inner=3, r=1 / 6.0, c=(0.0, 1 / 6.0)):
    th = np.linspace(-math.pi / 2, 0.0, n_inner + 2)
    return [[c[0] + r * math.cos(t), c[1] + r * math.sin(t)] for t in th]


def test_quarter_arc_resampled_on_circle():
    out = scene.edge_arc_uv(quarter())
    assert out is not None and len(out) == int(math.ceil((math.pi / 2) / gfx.ARC_SEG)) + 1
    P = np.asarray(out)
    assert np.allclose(np.linalg.norm(P - [0.0, 1 / 6.0], axis=1), 1 / 6.0, atol=1e-9)
    assert np.allclose(P[0], quarter()[0]) and np.allclose(P[-1], quarter()[-1])
    # max chord deviation from the arc: 22.5 degree samples give r (1 - cos 11.25) = 3.2e-3 ft, 5 degree resampling 1.6e-4
    mid = (P[:-1] + P[1:]) / 2
    assert (1 / 6.0 - np.linalg.norm(mid - [0.0, 1 / 6.0], axis=1)).max() < 2e-4


def test_non_circular_or_straight_samples_kept():
    assert scene.edge_arc_uv([[0, 0], [1, 0]]) is None                       # straight edge, no interior point
    assert scene.edge_arc_uv([[0, 0], [0.5, 0], [1, 0]]) is None             # collinear
    t = np.linspace(0, math.pi / 2, 7)
    assert scene.edge_arc_uv([[2 * math.cos(a), math.sin(a)] for a in t]) is None     # ellipse quarter: keep Revit's samples
    assert scene.edge_arc_uv([[0, 0], [1, 1], [2, 0], [3, 1], [4, 0]]) is None        # zigzag


def test_face_loop_uses_edge_samples(monkeypatch):
    """one planar face: a quarter-circle edge + two straight edges; the reader's loop is the chord triangle, the drawn fill must follow the arc"""
    import sys, types
    pl = ([0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0])
    fake = types.SimpleNamespace(planar_faces=lambda geo: [{'handle': 7, 'loops': [[[0, 0, 0], [1 / 6.0, 1 / 6.0, 0], [0, 1 / 6.0, 0], [0, 0, 0]]]}],
                                 plane_of=lambda s: pl, uv3d=lambda p, u, v: [u, v, 0.0])
    monkeypatch.setitem(sys.modules, 'rvt_brep', fake)
    arc = quarter()
    def edge(pts): return {'ptr': 0, 'obj': {'m_GInfo': {'m_categoryId': 126}, 'm_flags': 7, 'm_pFace': [{'ref': 7}, None],
                                   'm_firstAndLastEdgePnts': [{'ptr': 0, 'obj': {'uv': [pts[0], [0, 0]]}}, {'ptr': 0, 'obj': {'uv': [pts[-1], [0, 0]]}}],
                                   'm_interiorEdgePnts': [{'ptr': 0, 'obj': {'uv': [q, [0, 0]]}} for q in pts[1:-1]]}}
    geo = {'m_pFaces': [{'handle': 7, 'ptr': 0, 'obj': {'m_pSurf': {'k': 1}, 'm_pGFilling': {'obj': {'m_patternId': 5}}}}],
           'm_pEdges': [edge(arc), edge([arc[-1], [0.0, 1 / 6.0]]), edge([[0.0, 1 / 6.0], arc[0]])]}
    w = scene.Walker.__new__(scene.Walker)
    w.f = types.SimpleNamespace(eid=lambda x: x); w.invisible_gs = set(); w.is_2d = lambda e: True
    out = {'curves': [], 'fills': []}
    w._fills_from_faces(geo, [{'m_pGFilling': {'obj': {'m_patternId': 5}}}], np.eye(3), np.zeros(3), 0, 1, out)
    L = np.asarray(out['fills'][0]['loops'][0])[:, :2]
    assert len(L) > 15                                                         # chord triangle had 4 points
    on_arc = np.abs(np.linalg.norm(L - [0.0, 1 / 6.0], axis=1) - 1 / 6.0) < 1e-9
    assert on_arc.sum() >= 18
    monkeypatch.setenv('RVT_EDGE_ARCS', '0'); out = {'curves': [], 'fills': []}
    w._fills_from_faces(geo, [{'m_pGFilling': {'obj': {'m_patternId': 5}}}], np.eye(3), np.zeros(3), 0, 1, out)
    assert len(out['fills'][0]['loops'][0]) == 4
