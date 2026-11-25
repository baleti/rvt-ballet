"""matchlines (category -2000193) are drawn in plans from their sketch's lines in the Matchline object style
(Revit 2023 PDF rme_basic E201: two heavy dashed lines; the Matchline record itself keeps no graphics)"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw

TAG = {1: 'GLine', 2: 'GElement'}
G = {'fields': {'m_subNodes': [{'ptr': 2, 'obj': {'m_subNodes': [
    {'ptr': 1, 'obj': {'m_origin': [-62.7, -2.8, 0.3], 'm_dirVec': [1.0, 0.0, 0.0], 'm_endParams': [0.0, 239.5]}},
    {'ptr': 1, 'obj': {'m_origin': [-62.7, 95.0, 0.3], 'm_dirVec': [1.0, 0.0, 0.0], 'm_endParams': [0.0, 154.2]}}]}}]}}


def _drawer(hidden=()):
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.f = types.SimpleNamespace(recs=lambda c: [{'id': 590089, 'fields': {'m_sketchId': 590088}}] if c == 'Matchline' else [],
                                eid=lambda v: v, graphics=lambda i: G if i == 590088 else None, tagname=lambda p: TAG.get(p))
    d.vis = types.SimpleNamespace(effective=lambda v: v, hidden_categories=lambda v: (set(hidden), {}))
    d.stats = collections.Counter()
    return d


def test_matchline_lines():
    seen = []
    res = types.SimpleNamespace(line=lambda gs, cid, kind, eid, **k: seen.append(cid) or {'w': 4.0})
    P = []; _drawer().matchlines({'kind': 'plan'}, np.zeros(3), np.eye(3), res, P)
    assert [np.round(p['pts'], 1).tolist() for p in P] == [[[-62.7, -2.8], [176.8, -2.8]], [[-62.7, 95.0], [91.5, 95.0]]]
    assert seen == [-2000193] and all(p['layer'] == 'annotation' for p in P)
    P = []; _drawer(hidden=(-2000193,)).matchlines({'kind': 'plan'}, np.zeros(3), np.eye(3), res, P)
    assert P == []
