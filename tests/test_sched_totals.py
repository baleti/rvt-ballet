"""group footers print the group's sum under 'Calculate totals' fields (m_displayType 1), Revit 2024 PDF Snowdon HVAC M002 / Electrical E010"""
from rvtsheets.schedule import group_rows, column_format, format_total


def _d(total=True):
    return {'gflags': [4 | 16 | 64], 'fields': [{'heading': 'Number'}, {'heading': 'Area', 'total': total}], 'grand': (0, 0, 0, '')}


def _out():
    k = lambda s: [((1, 0.0, s), 0)]
    return [(1, k('Parking'), ['101', 'Not Enclosed']), (2, k('Parking'), ['102', 'Not Enclosed']),
            (3, k('L1'), ['201', '120 SF']), (4, k('L1'), ['202', '35 SF'])]


def test_footer_totals():
    rows = group_rows(_out(), _d(), 2)
    feet = [list(r) for r in rows if getattr(r, 'kind', None) == 'footer']
    assert feet == [['Parking: 2', '0 SF'], ['L1: 2', '155 SF']]


def test_no_total_flag_keeps_plain_footer():
    feet = [list(r) for r in group_rows(_out(), _d(False), 2) if getattr(r, 'kind', None) == 'footer']
    assert feet == [['Parking: 2', ''], ['L1: 2', '']]


def test_format():
    assert column_format(['1.50 m', 'x', '2 m']) == (2, 'm') and column_format(['Not Enclosed']) is None
    assert format_total(332664.0, 0, 'VA') == '332664 VA'
