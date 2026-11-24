"""schedule grouping of the first sort field (schedule.group_rows), flags as in Snowdon HVAC M002 (Revit 2024 PDF)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.schedule import group_rows, Row


def rows(levels):
    return [(i, [((1, 0.0, lv), 0)], [str(i), lv]) for i, lv in enumerate(levels)]


def test_footer_title_count_blank_and_grand_total(monkeypatch):
    monkeypatch.delenv('RVT_SCHED_GROUPS', raising=False)
    d = {'gflags': [116], 'grand': (1, 1, 1, 'Grand total')}            # Space Schedule: 'L4: 12' + blank line
    out = group_rows(rows(['L4', 'L4', 'L5']), d, 2)
    texts = [r[0] for r in out]
    assert texts == ['0', '1', 'L4: 2', '', '2', 'L5: 1', '', 'Grand total: 3']
    assert isinstance(out[2], Row) and out[3].kind == 'blank'


def test_title_only_footer_and_no_grouping():
    assert [r[0] for r in group_rows(rows(['L1', 'L2']), {'gflags': [52], 'grand': (0, 0, 0, '')}, 2)] == ['0', 'L1', '', '1', 'L2', '']
    assert group_rows(rows(['L1']), {'gflags': [0], 'grand': (0, 0, 0, '')}, 2) == [['0', 'L1']]


def test_level_keys_carry_the_name_for_footer_titles():
    out = group_rows([(1, [((0, -10.0, 'Parking'), 0)], ['E1', 'Parking']), (2, [((0, 0.0, 'L1 - Block 35'), 0)], ['101', 'L1'])], {'gflags': [116], 'grand': (0, 0, 0, '')}, 2)
    assert [r[0] for r in out] == ['E1', 'Parking: 1', '', '101', 'L1 - Block 35: 1', '']


def test_group_header_rows_and_blank_group_title(monkeypatch):
    """flag 2 = group header row (Revit 2024 PDF Snowdon E010 Electrical Analytical Load Schedule, flags 118): one row with the group's
    title above its rows, empty for the blank group, whose footer reads ': 3' (not '0: 3')"""
    monkeypatch.delenv('RVT_SCHED_GROUPS', raising=False)
    d = {'gflags': [118], 'grand': (0, 0, 0, '')}
    src = [(1, [((1, 0.0, ''), 0)], ['ELEV1', '']), (2, [((1, 0.0, 'Commercial Tenant'), 0)], ['Tenant 105', 'Commercial Tenant'])]
    out = group_rows(src, d, 2)
    assert [r[0] for r in out] == ['', 'ELEV1', ': 1', '', 'Commercial Tenant', 'Tenant 105', 'Commercial Tenant: 1', '']
    assert out[0].kind == 'header' and out[4].kind == 'header'
