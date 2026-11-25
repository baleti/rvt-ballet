"""family reference planes (GGroup of four GFilter(dir comp 10) -> GLine) are not drawn in a project (Revit 2024 PDF Snowdon Site A101)"""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.scene import Walker

TAG = {1: 'GFilter', 2: 'GConditionDir', 3: 'GLine', 4: 'GGroup'}


def _w():
    w = Walker.__new__(Walker)
    w.f = types.SimpleNamespace(tagname=lambda p: TAG.get(p))
    w._col = types.SimpleNamespace(deref=lambda n: n)
    return w


def _filt(comp, leaf=3):
    return {'ptr': 1, 'obj': {'m_oConditions': [{'ptr': 2, 'obj': {'m_comp': comp, 'm_dir': [1, 0, 0]}}], 'm_subNodes': [{'ptr': leaf, 'obj': {}}]}}


def test_ref_plane_group():
    w = _w()
    assert w._ref_plane_group({'m_subNodes': [_filt(10) for _ in range(4)]})
    assert not w._ref_plane_group({'m_subNodes': [_filt(10), _filt(6)]})            # a real direction-dependent line
    assert not w._ref_plane_group({'m_subNodes': [_filt(10), _filt(10, leaf=4)]})   # a group, not a single line
    assert not w._ref_plane_group({'m_subNodes': [_filt(10)]})
