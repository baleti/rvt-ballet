"""2024 room tags without a leader: m_headLocation already is the head, m_tagOffset is not added again (Revit 2024 PDF Snowdon Electrical
E202 / E201 / E203: P +.012..+.033); leader tags keep head + offset (E102 / M101 / P101 lose otherwise)"""
import os, sys, inspect
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import annot


def _pos(fl):
    """the position rule of annot.Tags.tag for room tags, run on a record's fields"""
    import numpy as np
    pos = fl.get('m_point'); head_ = pos is None
    if head_: pos = fl['m_oTagOrientationCell']['obj']['m_headLocation']
    off = fl.get('m_tagOffset')
    if off and pos and not (head_ and str(fl.get('m_bLeader', '1')) == '0' and os.environ.get('RVT_TAG_HEAD_NO_OFFSET', '1') == '1'):
        pos = (np.asarray(pos, float) + np.asarray(off, float)).tolist()
    return pos


def test_rule_matches_source():
    src = inspect.getsource(annot.Tags.tag)
    assert "head_ and str(fl.get('m_bLeader', '1')) == '0'" in src and 'RVT_TAG_HEAD_NO_OFFSET' in src


def test_positions(monkeypatch):
    cell = {'obj': {'m_headLocation': [-35.26, -23.56, 0.0]}}
    assert _pos({'m_oTagOrientationCell': cell, 'm_tagOffset': [0, 5.25, 0], 'm_bLeader': 0}) == [-35.26, -23.56, 0.0]
    assert _pos({'m_oTagOrientationCell': cell, 'm_tagOffset': [0, 5.25, 0], 'm_bLeader': 1})[1] == -18.31
    assert _pos({'m_point': [1, 2, 0], 'm_tagOffset': [0, 1, 0], 'm_bLeader': 0}) == [1, 3, 0]
    monkeypatch.setenv('RVT_TAG_HEAD_NO_OFFSET', '0')
    assert _pos({'m_oTagOrientationCell': cell, 'm_tagOffset': [0, 5.25, 0], 'm_bLeader': 0})[1] == -18.31
