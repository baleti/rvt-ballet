"""scope-box grids run past the box by the annotation offset x scale (datums.scope_box_extend), pinned to Revit's PDF of Snowdon HVAC L3"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.datums import scope_box_extend


def test_one_inch_at_eighth_scale_is_eight_feet_each_end():
    a, b = scope_box_extend([0.0, -30.95], [0.0, 48.01], [1 / 12.0] * 4, 96)       # grid 1: box y -30.95 .. 48.01
    assert np.allclose(a, [0, -38.95]) and np.allclose(b, [0, 56.01])


def test_default_offset_and_degenerate():
    a, b = scope_box_extend([0, 0], [10, 0], None, 48)
    assert np.allclose(a, [-4, 0]) and np.allclose(b, [14, 0])
    a, b = scope_box_extend([1, 1], [1, 1], None, 96)
    assert np.allclose(a, [1, 1]) and np.allclose(b, [1, 1])


class _F:
    def __init__(self, recs): self.r = recs
    def rec(self, i, *a): return self.r.get(i)
    def eid(self, x): return x


def test_extent_governed_by_scope_box():
    from rvtsheets.datums import scope_box_governed
    f = _F({1411098: {'class': 'VolumeOfInterest'}, 1363260: {'class': 'DBView'}})
    assert scope_box_governed(f, {'m_dbViewId': 1411098, 'm_bubbleEnd': 41.1})
    assert not scope_box_governed(f, {'m_dbViewId': 1363260}) and not scope_box_governed(f, {}) and not scope_box_governed(f, {'m_dbViewId': 5})
    os.environ['RVT_SCOPEBOX_GRIDEXT'] = '0'
    try: assert not scope_box_governed(f, {'m_dbViewId': 1411098})
    finally: os.environ.pop('RVT_SCOPEBOX_GRIDEXT')
