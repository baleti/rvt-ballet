"""matchlines are clipped to the view's crop region (Revit 2023 PDF rme_basic E301: matchline 590089's second sketch line lies outside the
Level 1 lighting plan crop and is not printed; R .827 -> .904)"""
import os, sys, collections, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw, compose


def test_clip_seg_rect():
    r = (0, 0, 10, 5)
    a, b = viewdraw._clip_seg_rect([-5, 2], [20, 2], r); assert np.allclose(a, [0, 2]) and np.allclose(b, [10, 2])
    assert viewdraw._clip_seg_rect([-5, 8], [20, 8], r) is None
    a, b = viewdraw._clip_seg_rect([1, 1], [2, 2], r); assert np.allclose(a, [1, 1]) and np.allclose(b, [2, 2])


def _drawer():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d.stats = collections.Counter()
    d.vis = types.SimpleNamespace(effective=lambda v: v, hidden_categories=lambda v: (set(), None))
    def line(o, dv): return {'ptr': 1, 'obj': {'m_origin': o, 'm_dirVec': dv, 'm_endParams': [0, 1]}}
    g = {'fields': {'m_subNodes': [line([-60, -3, 0], [240, 0, 0]), line([-60, 95, 0], [150, 0, 0])]}}
    d.f = types.SimpleNamespace(recs=lambda c: [{'id': 7, 'fields': {'m_sketchId': 'EID(9)'}}], eid=lambda x: 9, graphics=lambda i: g, tagname=lambda p: 'GLine')
    return d


def test_matchline_clipped(monkeypatch):
    monkeypatch.setattr(compose, 'crop_rect_uv', lambda v: (-48, -10, 84, 139))
    res = types.SimpleNamespace(line=lambda *a, **k: {'w': 1})
    P = []; _drawer().matchlines({}, np.zeros(3), np.eye(3), res, P)
    assert len(P) == 2 and np.allclose(P[0]['pts'], [[-48, -3], [84, -3]])
    monkeypatch.setattr(compose, 'crop_rect_uv', lambda v: (-48, 83, 84, 139))
    P = []; d = _drawer(); d.matchlines({}, np.zeros(3), np.eye(3), res, P)
    assert len(P) == 1 and d.stats['matchline_outside_crop'] == 1
    monkeypatch.setenv('RVT_MATCHLINE_CROP', '0')
    P = []; _drawer().matchlines({}, np.zeros(3), np.eye(3), res, P); assert len(P) == 2 and P[0]['pts'][0] == [-60.0, -3.0]
