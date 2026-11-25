"""wire tick marks and home run arrows (RVT_WIRE_TICKS=1, off by default until the wiring 'show tick marks' setting is decoded):
Snowdon E202 R .861 -> .872 (F1 +.003), rme_basic E201 F1 -.003"""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _d(params):
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d.stats = collections.Counter(); d._scale = 72 * 12      # 1 pt = 1 ft
    d.f = types.SimpleNamespace(params=lambda: {5: {'params': params}})
    return d


def _rec(refs, arc):
    conn = [{'obj': {'m_arrRefs': [0] * n}} for n in refs]
    return {'fields': {'m_pConnectorManager': {'obj': {'m_connPtrArray': conn}}, 'm_bDrawCircularArc': arc}}


P3 = {'Hot Conductors': 1, 'Neutral Conductors': 1, 'Ground Conductors': 1}
UV = [[0.0, 0.0], [100.0, 0.0]]
ST = {'w': 0.3, 'rgb': [0, 0, 0], 'dash': None}


def test_ticks_middle_and_hot_longer():
    out = _d(P3).wire_marks(_rec([2, 2], 1), 5, UV, ST)
    ticks = [np.asarray(p['pts']) for p in out if p.get('part') == 'tick']
    assert len(ticks) == 3 and not any(p.get('part') == 'arrow' for p in out)
    xs = sorted(t[0, 0] for t in ticks); assert abs(xs[1] - 50) < 1e-9 and abs(xs[2] - xs[1] - 2.1) < 1e-9
    L = sorted(np.hypot(*(t[1] - t[0])) for t in ticks); assert abs(L[0] - 9.2) < 1e-9 and abs(L[-1] - 12.2) < 1e-9


def test_home_run_arrow_beyond_end_and_spline_rule():
    out = _d(P3).wire_marks(_rec([2, 1], 0), 5, UV, ST)
    ar = [p for p in out if p.get('part') == 'arrow'][0]['loops'][0]
    assert np.allclose(ar[1], [109.6, 0])                                   # tip 9.6 pt past the open end
    assert abs(np.asarray([p['pts'] for p in out if p.get('part') == 'tick'])[:, :, 0].mean() - 25) < 1e-9
    assert not [p for p in _d(P3).wire_marks(_rec([2, 2], 0), 5, UV, ST) if p.get('part') == 'tick']      # spline between devices: none
