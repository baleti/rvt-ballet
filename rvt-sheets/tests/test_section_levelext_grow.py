"""plan without an extent record for a section, but with records for others: the same-level plan's record is borrowed only where it
lengthens the crop-fitted line (annot.section_grow_ends, RVT_SECTION_LEVELEXT_GROW). Synthetic numbers shaped like Snowdon Plumbing
P402 (borrowed start 2.8 ft beyond ours: grows) and P200 (borrowed start shorter: kept)"""
import os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import annot


def test_grow_only_outwards():
    P = np.array([[-29.0, 5.0, 0.0], [10.0, 5.0, 0.0]])
    longer = np.array([[-31.83, 5.0], [8.0, 5.0]])        # start further out, end inside
    Q = annot.section_grow_ends(P, longer)
    assert Q[0, 0] == -31.83 and Q[-1, 0] == 10.0
    shorter = np.array([[-26.96, 5.0], [12.5, 5.0]])      # start inside, end further out
    Q = annot.section_grow_ends(P, shorter)
    assert Q[0, 0] == -29.0 and Q[-1, 0] == 12.5


def _doc(monkeypatch, ext):
    doc = {'views': {1: {'kind': 'plan', 'level': 9}, 2: {'kind': 'plan', 'level': 9}, 3: {'kind': 'plan', 'level': 8}}}
    monkeypatch.setattr(annot, 'view_extents', lambda d, vid: ext.get(vid, {}))
    return types.SimpleNamespace(doc=doc)


def test_borrow_with_grow_flag(monkeypatch):
    ext = {1: {55: {'m_horzExtents': [0, 1]}}, 2: {7: {'m_horzExtents': [-31.83, 8.0], 'm_croppedHorzExtents': [-20, 5]}},
           3: {7: {'m_horzExtents': [-99, 99]}}}
    dr = _doc(monkeypatch, ext)
    monkeypatch.delenv('RVT_SECTION_LEVELEXT_EMPTY', raising=False)
    assert annot.section_extent_record(dr, 1, 7) == {}                       # plan has records: no plain borrow
    assert annot.section_extent_record(dr, 1, 7, _grow=True) == {'m_horzExtents': [-31.83, 8.0]}   # same level only, uncropped
