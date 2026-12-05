"""RVT_CW_NOMERGE: a curtain wall's cut region is not unioned with the ordinary walls it touches. draw() drops every prim whose elem is a curtain
wall (RVT_CURTAIN_BODY); a union keyed on the curtain wall used to take the joined ordinary walls' cut outlines with it (rme 2022 E301)."""
import numpy as np
from rvtsheets.viewdraw import ViewDrawer

WALL = -2000011
ST = {'w': 0.25, 'rgb': [0, 0, 0], 'dash': None, 'pen': 3}


def _cut(eid, x0, y0, x1, y1):
    l = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    return {'t': 'cut', 'loops': [l], 'segs': [[a, b] for a, b in zip(l, l[1:])], 'style': dict(ST), 'elem': eid, 'cat': WALL, 'layer': 'cut'}


def _vd(cw):
    vd = object.__new__(ViewDrawer); vd._cw = set(cw); return vd


def _surviving_long_edge(prims, cw):
    # what draw() keeps after RVT_CURTAIN_BODY: prims not keyed on a curtain wall
    kept = [p for p in prims if p.get('elem') not in cw]
    return any(abs(a[0] - 1.0) < 1e-6 and abs(b[0] - 1.0) < 1e-6 and abs(a[1] - b[1]) > 20 for p in kept for a, b in p['segs'])


def test_curtain_wall_first_keeps_ordinary_outline(monkeypatch):
    monkeypatch.delenv('RVT_CW_NOMERGE', raising=False); monkeypatch.delenv('RVT_CURTAIN_BODY', raising=False)
    prims = [_cut(10, -20, 30, 0, 30.5), _cut(11, 0, 0, 1, 30)]          # curtain wall 10 (listed first) joins the end of ordinary wall 11
    out = _vd({10}).merge_cut_outlines(prims)
    assert _surviving_long_edge(out, {10})


def test_flag_off_reproduces_the_loss(monkeypatch):
    monkeypatch.setenv('RVT_CW_NOMERGE', '0')
    prims = [_cut(10, -20, 30, 0, 30.5), _cut(11, 0, 0, 1, 30)]
    out = _vd({10}).merge_cut_outlines(prims)
    assert not _surviving_long_edge(out, {10})


def test_ordinary_walls_still_union(monkeypatch):
    monkeypatch.delenv('RVT_CW_NOMERGE', raising=False)
    out = _vd(set()).merge_cut_outlines([_cut(10, -20, 30, 0, 30.5), _cut(11, 0, 0, 1, 30)])
    cuts = [p for p in out if p['t'] == 'cut']
    assert len(cuts) == 1 and sorted(cuts[0]['elems']) == [10, 11]
