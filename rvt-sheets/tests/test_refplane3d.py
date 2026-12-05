"""3D family reference planes (GFilter with one GConditionDir comparison 0 over one face-frame GGroup of four GFilter(comp 10) -> GLine)
are never printed: 2022 rst_advanced pile caps (symbol 140767) drew their centre / face planes across the caps in plan and down the piles in
sections where Revit's PDF has no ink (S-1.0 'Typical Column Detail' viewport P .665). Face frames WITHOUT the comp-0 parent stay (framing)."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.scene import Walker

TAG = {1: 'GFilter', 2: 'GConditionDir', 3: 'GLine', 4: 'GGroup', 5: 'GConditionInt'}


def _w():
    w = Walker.__new__(Walker)
    w.f = types.SimpleNamespace(tagname=lambda p: TAG.get(p), eid=lambda v: v)
    w._col = types.SimpleNamespace(deref=lambda n: n)
    w.is_2d = lambda e: False
    return w


def _filt(comp, leaf=3, cptr=2, neg=0):
    return {'ptr': 1, 'obj': {'m_oConditions': [{'ptr': cptr, 'obj': {'m_comp': comp, 'm_dir': [1, 0, 0], 'm_negateDirCondition': neg}}],
                              'm_subNodes': [{'ptr': leaf, 'obj': {}}]}}


def _frame():
    return {'ptr': 4, 'obj': {'m_subNodes': [_filt(10) for _ in range(4)]}}


def _plane(**kw):
    p = _filt(0, **kw); p['obj']['m_subNodes'] = [_frame()]; return p


def test_ref_plane_shape():
    w = _w()
    assert w._ref_plane(_plane()['obj'], _plane()['obj']['m_oConditions'])
    assert not w._ref_plane(_plane(neg=1)['obj'], _plane(neg=1)['obj']['m_oConditions'])          # negated: not a plane filter
    assert not w._ref_plane(_plane(cptr=5)['obj'], _plane(cptr=5)['obj']['m_oConditions'])       # detail-level condition
    p = _plane(); p['obj']['m_subNodes'].append(_frame())                                         # two groups: not the pattern
    assert not w._ref_plane(p['obj'], p['obj']['m_oConditions'])
    q = _filt(0)                                                                                  # comp 0 straight over a line (no frame group)
    assert not w._ref_plane(q['obj'], q['obj']['m_oConditions'])


def test_ref_plane_switch(monkeypatch):
    w = _w(); p = _plane()
    monkeypatch.setenv('RVT_REFPLANE3D', '0')
    assert not w._ref_plane(p['obj'], p['obj']['m_oConditions'])


def test_node_skips_ref_plane_but_keeps_frames():
    w = _w(); reached = []
    w._node_body = lambda n, x, cls, gi, g, R, o, depth, out, eid: reached.append(cls)
    w._face_frame_group = Walker._face_frame_group.__get__(w)
    out = {'curves': []}
    Walker.node(w, _plane(), None, None, 0, out, -1, 7)
    assert reached == [] and w.ref_planes_skipped == 1
