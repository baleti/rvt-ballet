"""section cuts: open chains are kept unless they lie on a closed loop's outline (2021 Technical school main stair section: tread pieces)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import _open_cut_fragments

SQ = [[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]]


def test_open_on_outline_dropped_other_kept(monkeypatch):
    monkeypatch.delenv('RVT_CUT_KEEP_OPEN', raising=False)
    touching = [[0.5, 1], [1.5, 1]]                      # a face lying in the plane: on the square's top edge
    tread = [[3, 0], [3, 0.6], [4, 0.6]]                 # a separate tread piece away from it
    assert _open_cut_fragments([touching, tread], [SQ]) == [tread]
    straight = [[3, 2], [4, 2], [6, 2]]                  # a straight run away from the loop: an edge-on face, dropped (Commercial A-04)
    assert _open_cut_fragments([straight, tread], [SQ]) == [tread]
    monkeypatch.setenv('RVT_CUT_KEEP_OPEN', '0')
    assert _open_cut_fragments([touching, tread], [SQ]) == []
