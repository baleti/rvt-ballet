"""graphical column schedule placements show only their own segment rows (gcsched.segment; Viewport m_rowsFrom..m_rowsThru)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.gcsched import segment


def test_one_placement_one_segment():
    # 2020 rst_advanced: view 164085 placed on S-2.0..S-2.6 with rows 1..1 .. 7..7 (Revit PNG of S-2.1 shows one segment only)
    prims = [{'gcs_page': k, 'id': k} for k in range(7)] + [{'id': 'title'}]
    assert [p['id'] for p in segment(prims, (2, 2))] == [1, 'title']
    assert [p['id'] for p in segment(prims, (3, 5))] == [2, 3, 4, 'title']


def test_no_rows_keeps_everything():
    prims = [{'gcs_page': 0}, {'gcs_page': 1}]
    assert segment(prims, None) == prims and segment(prims, (None, None)) == prims


def test_wide_projection_is_dropped_member_lines_kept():
    from rvtsheets.gcsched import split_wide
    member = {'t': 'line', 'pts': [[42.476, 12.467], [42.476, 24.934]]}
    flat = {'t': 'segs', 'segs': [[[-31.897, 24.934], [185.934, 24.934]]]}       # 2020 rst_advanced column 151662 in GCS view 164085
    kept, wide = split_wide([member, flat], 1.476)
    assert kept == [member] and wide == [flat]
    assert split_wide([member], 0.0) == ([member], [])
