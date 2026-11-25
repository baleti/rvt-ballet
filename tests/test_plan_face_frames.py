"""per-view-direction face outlines (GGroup of four GFilter(dir comp 10) -> GLine) are marked 'frame'; plans skip them for non-structural
families (Revit 2024 PDF Snowdon Site A101 'Union Station') and keep them for structural framing (rst_basic 2022 S101)"""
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


def test_face_frame_group():
    w = _w()
    assert w._face_frame_group({'m_subNodes': [_filt(10) for _ in range(4)]})
    assert not w._face_frame_group({'m_subNodes': [_filt(10), _filt(6)]})
    assert not w._face_frame_group({'m_subNodes': [_filt(10), _filt(10, leaf=4)]})
    assert not w._face_frame_group({'m_subNodes': [_filt(10)]})


def test_frame_marker():
    w = _w(); calls = []
    def node_body(n, R, o, depth, out, gs, eid):
        if getattr(w, '_in_frame', False): out['curves'].append({'pts': [[0, 0, 0], [1, 0, 0]]}); calls.append(1); return
        return Walker.node(w, n, R, o, depth, out, gs, eid)
    w.node = node_body
    out = {'curves': [{'pts': []}]}
    grp = {'ptr': 4, 'obj': {'m_subNodes': [_filt(10) for _ in range(4)]}}
    w.f = types.SimpleNamespace(tagname=lambda p: TAG.get(p), eid=lambda v: v)
    w.is_2d = lambda e: False
    Walker.node(w, grp, None, None, 0, out, -1, 7)
    assert calls == [1] and out['curves'][0].get('frame') is None and out['curves'][1]['frame'] is True and not w._in_frame
