"""shaded sections / elevations: the topography poche is filled with the earth material's shading colour under its cut pattern
(Revit 2020 image export, Commercial A-03 elevations: brown band below grade; R .891 -> .954)"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _poche(shaded, monkeypatch):
    # a flat ground triangle pair at z = 0 crossing the cut plane y = 0 (view: u = x, v = z, w = -y)
    T = [[-10, -5, 0], [10, -5, 0], [10, 5, 0], [-10, -5, 0], [10, 5, 0], [-10, 5, 0]]
    monkeypatch.setitem(sys.modules, 'rvt_elemmesh', types.SimpleNamespace(element_mesh=lambda g, e: {'tris': T}))
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.f = types.SimpleNamespace(g=None); d.stats = collections.Counter(); d.doc = {'fill_patterns': {}}
    d.materials = lambda: {7: {'name': 'Earth', 'color': [97, 75, 62], 'cut_pattern': {}}}
    res = types.SimpleNamespace(line=lambda *a, **k: {'w': 0.3, 'rgb': [0, 0, 0], 'dash': None})
    Mv = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])
    prims = []
    d.topo_poche(1, -2001340, {}, np.zeros(3), Mv, 0.0, 96, res, prims, crop=None, shaded=shaded)
    return prims


def test_shaded_poche_is_filled(monkeypatch):
    fills = [p for p in _poche(True, monkeypatch) if p['t'] == 'fill']
    assert len(fills) == 1 and fills[0]['color'] == [97, 75, 62] and fills[0]['layer'] == 'cut_fill'


def test_hidden_line_poche_not_filled(monkeypatch):
    assert not [p for p in _poche(False, monkeypatch) if p['t'] == 'fill']
