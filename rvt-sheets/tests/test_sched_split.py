"""schedules split across placements (schedule.split_segment, view m_segmentRecords)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.schedule import split_segment


def test_two_segments_rows_continue():
    segs = [(0.396, [11]), (0.167, [12])]            # Snowdon Electrical E010 'Meter Bank Schedule'
    head, row = 0.1, 0.02
    (a, b), h = split_segment(segs, 11, head, row)
    assert (a, b) == (0, 14) and h == 0.396
    (a, b), h = split_segment(segs, 12, head, row)
    assert a == 14 and b is None and h == 0.167


def test_not_split_or_unknown_instance():
    assert split_segment([(0.4, [11])], 11, 0.1, 0.02) is None
    assert split_segment([(0.4, [11]), (0.2, [12])], 99, 0.1, 0.02) is None
    assert split_segment(None, 11, 0.1, 0.02) is None
