"""Revit 2024 toposolid contours in plans: upward faces cut at the ContourSpacingElem ranges (Snowdon Site A101: primary 10 ft, secondary 1 ft)"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _grid_slope(n=10, size=10.0, rise=0.25):
    tris = []
    for i in range(n):
        for j in range(n):
            x0, y0, x1, y1 = i * size, j * size, (i + 1) * size, (j + 1) * size
            z = lambda x: rise * x
            tris += [[[x0, y0, z(x0)], [x1, y0, z(x1)], [x1, y1, z(x1)]], [[x0, y0, z(x0)], [x1, y1, z(x1)], [x0, y1, z(x0)]]]
    tris.append([[0, 0, 0.0], [400, 0, 30.0], [0, 400, 0.0]])          # a sliver fan triangle
    return tris


def test_contours(monkeypatch):
    monkeypatch.setitem(sys.modules, 'rvt_elemmesh', types.SimpleNamespace(element_mesh=lambda g, e: {'tris': _grid_slope()}))
    rec = lambda sub, step, use='1': {'fields': {'m_useThisRange': use, 'm_oRange': {'ptr': 1, 'obj': {'m_start': 0.0, 'm_step': step, 'm_stop': 0.0, 'm_subcategoryId': sub}}}}
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.f = types.SimpleNamespace(g=None, eid=lambda v: v, recs=lambda c: [rec(-2001343, 1.0), rec(-2001342, 10.0)] if c == 'ContourSpacingElem' else [])
    d.stats = collections.Counter()
    assert [r[1] for r in d.contour_ranges()] == [10.0, 1.0]
    styles = []
    res = types.SimpleNamespace(line=lambda gs, cid, kind, eid, ov=None: styles.append(cid) or {'w': 0.1, 'rgb': [0, 0, 0], 'dash': None})
    db = types.SimpleNamespace(visible_parts=lambda segs, eps: [(a, b) for a, b in segs])
    prims = []
    d.toposolid_contours(7, {}, np.zeros(3), np.eye(3), db, 0.01, res, prims)
    # slope 0.25 over 100 ft: z 0..25 -> primary at 0, 10, 20 and secondary at the other 23 whole feet; each contour crosses 10 rows x 2 tris
    assert styles == [-2001342, -2001343]
    xs = sorted({round(s[0][0], 3) for s in prims[0]['segs']}); assert xs == [0.0, 40.0, 80.0]
    assert len({round(s[0][0], 3) for s in prims[1]['segs']}) == 23
    assert all(max(abs(s[0][1]), abs(s[1][1])) <= 100.0 + 1e-9 for p in prims for s in p['segs'])     # nothing from the 400 ft sliver
