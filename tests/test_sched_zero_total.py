"""a 'Calculate totals' column whose cells hold no number (rooms / spaces 'Not Enclosed') still prints its group sum: 0 in the field's unit
(Revit 2024 PDF Snowdon HVAC M002 Space Schedule: 'Parking: 6' then '0 SF' under Area in every group footer)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import schedule


def _d(zero):
    return {'gflags': [4 | 16 | 64], 'fields': [{'heading': 'Level'}, {'heading': 'Area', 'total': True}], 'grand': (0, 0, 0, ''), 'zero': zero}


def _out():
    k = lambda t: [((1, 0.0, t), 0)]
    return [(1, k('Parking'), ['Parking', 'Not Enclosed']), (2, k('Parking'), ['Parking', 'Not Enclosed']), (3, k('L1'), ['L1', 'Not Enclosed'])]


def test_zero_total_in_field_unit():
    rows = schedule.group_rows(_out(), _d({1: '0 SF'}), 2)
    foot = [r for r in rows if isinstance(r, schedule.Row)]
    assert [list(r) for r in foot] == [['Parking: 2', '0 SF'], ['L1: 1', '0 SF']]


def test_numeric_cells_unchanged():
    out = [(1, [((1, 0.0, 'A'), 0)], ['A', '120 SF']), (2, [((1, 0.0, 'A'), 0)], ['A', '30 SF'])]
    rows = schedule.group_rows(out, _d({1: '0 SF'}), 2)
    assert [list(r) for r in rows if isinstance(r, schedule.Row)] == [['A: 2', '150 SF']]
