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
    # the last blank line goes before the grand total (Revit 2024 PDF M002 Heat Recovery Unit Summary: 'L5' then 'Grand total: 37')
    assert texts == ['0', '1', 'L4: 2', '', '2', 'L5: 1', 'Grand total: 3']
    assert isinstance(out[2], Row) and out[3].kind == 'blank'
    monkeypatch.setenv('RVT_SCHED_GRANDBLANK', '0')
    assert [r[0] for r in group_rows(rows(['L4', 'L4', 'L5']), d, 2)][-2:] == ['', 'Grand total: 3']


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


def test_group_footer_column_totals(monkeypatch):
    """'Calculate totals' fields sum per group footer with the cells' unit (Revit 2024 PDF Snowdon E010: '332664 VA' under Apparent Load)"""
    from rvtsheets.schedule import group_rows, column_totals
    monkeypatch.delenv('RVT_SCHED_TOTALS', raising=False)
    assert column_totals([['a', '51676 VA', '2.50'], ['b', '30306 VA', '1.25']], [False, True, True]) == ['', '81982 VA', '3.75']
    d = {'gflags': [4], 'fields': [{}, {'total': True}], 'grand': (0, 0, 0, '')}
    out = [(1, [((1, 0, 'A'),)], ['x', '10 VA']), (2, [((1, 0, 'A'),)], ['y', '5 VA']), (3, [((1, 0, 'B'),)], ['z', '7 VA'])]
    rows = group_rows(out, d, 2)
    assert [list(r) for r in rows] == [['x', '10 VA'], ['y', '5 VA'], ['', '15 VA'], ['z', '7 VA'], ['', '7 VA']]
    monkeypatch.setenv('RVT_SCHED_TOTALS', '0')
    assert [list(r) for r in group_rows(out, d, 2)] == [['x', '10 VA'], ['y', '5 VA'], ['z', '7 VA']]


def test_column_totals_use_raw_values():
    """totals add unrounded values when the cell carries one (Revit 2024 E010: 649811 VA, the rounded cells sum to 649810)"""
    from rvtsheets.schedule import column_totals
    from rvtsheets.elecload import Num
    assert column_totals([[Num('10 VA', 10.4)], [Num('10 VA', 10.4)]], [True]) == ['21 VA']


def test_field_alignment_read():
    """schedule fields carry m_oStyle.m_horizontalAlignment (0 left, 1 centre, 2 right; Snowdon E010 bus schedule: Voltage 2, phases 1)"""
    import types
    from rvtsheets import schedule
    fld = lambda h, a: {'obj': {'m_columnHeading': h, 'm_paramElemId': 1, 'm_oStyle': {'ptr': 1, 'obj': {'m_horizontalAlignment': a}}}, 'ptr': 1}
    rec = {'fields': {'m_pSchema': {'ptr': 1, 'obj': {'m_pFields': [fld('Name', 0), fld('Voltage', 2), fld('Phases', 1)]}}}}
    f = types.SimpleNamespace(rec=lambda i, *a: rec, eid=lambda x: x)
    S = schedule.Schedules(types.SimpleNamespace(f=f, doc={'text_types': {}, 'fonts': {}}, dec=types.SimpleNamespace(param_names={}), cat_gstyle=lambda c: None))
    d = S.definition(1)
    assert [x['align'] for x in d['fields']] == [0, 2, 1]


def test_grid_runs_skip_bare_rows():
    """column lines stop at group header / footer / blank rows and restart at the next data row (Revit 2024 PDF Snowdon E010)"""
    from rvtsheets.schedule import grid_runs
    spans = [(10, 9, False), (9, 8, False), (8, 7, True), (7, 6, True), (6, 5, False), (5, 4, True)]
    assert grid_runs(spans, 11) == [(11, 8), (6, 5)]
    assert grid_runs([(10, 9, False)], 11) == [(11, 9)]


def test_heading_greedy_wrap():
    """Revit 2024 PDF Snowdon E010 meter bank: 'Total Connected Current' in a narrow column wraps to three lines"""
    from rvtsheets.schedule import wrap_words
    wide = lambda t: len(t) > 10
    assert wrap_words('Total Connected Current', wide) == ['Total', 'Connected', 'Current']
    assert wrap_words('Current Rating', lambda t: len(t) > 8) == ['Current', 'Rating']
    assert wrap_words('Number of Phases', lambda t: len(t) > 9) == ['Number of', 'Phases']


def test_split_segment_rows():
    """E010 meter bank: the segment height holds headings + rows (the title excluded by the caller); 17 rows fit segment 0"""
    from rvtsheets.schedule import split_segment
    segs = [(0.396, [7]), (0.167, [8])]
    (a, b), h = split_segment(segs, 7, 0.0396, 0.0208)
    assert (a, b) == (0, 17) and h == 0.396
    assert split_segment(segs, 8, 0.0396, 0.0208)[0] == (17, None)


def test_grand_total_carries_column_totals(monkeypatch):
    """Revit 2024 PDF Snowdon E010 load schedule: 'Utility: 2' then 'Grand total: 49 ... 1033304 VA' (no blank line between)"""
    for k in ('RVT_SCHED_GROUPS', 'RVT_SCHED_TOTALS', 'RVT_SCHED_GRANDSUM'): monkeypatch.delenv(k, raising=False)
    out_ = [(i, [((1, 0.0, lv), 0)], [lv, va]) for i, (lv, va) in enumerate([('A', '10 VA'), ('A', '5 VA'), ('B', '7 VA')])]
    d = {'gflags': [116], 'grand': (1, 1, 1, 'Grand total'), 'fields': [{}, {'total': True}]}
    out = group_rows(out_, d, 2)
    assert list(out[-2]) == ['B: 1', '7 VA'] and list(out[-1]) == ['Grand total: 3', '22 VA'] and out[-1].kind == 'grand'
    monkeypatch.setenv('RVT_SCHED_GRANDSUM', '0')
    out = group_rows(out_, d, 2); assert list(out[-1]) == ['Grand total: 3', ''] and out[-2].kind != 'blank'


def test_heading_pitch_by_font(monkeypatch):
    from rvtsheets.schedule import heading_pitch
    monkeypatch.delenv('RVT_SCHED_HDR_PITCH', raising=False)
    assert heading_pitch('Arial') == 1.124 and heading_pitch('Trebuchet MS') == 1.26


def test_low_id_level_prints_its_name(monkeypatch):
    """Snowdon HVAC 2024 M002 Heat Recovery Unit Summary: HRU109A's Level is element 30 ('L1 - Block 43'); ids <= 1000 used to print as numbers"""
    from rvtsheets.schedule import Schedules
    S = Schedules.__new__(Schedules)
    S._params = {30: {'class': 'Level', 'params': {'Name': 'L1 - Block 43'}}}
    S.name_of = lambda eid, pname='': 'L1 - Block 43' if eid == 30 else str(eid)
    monkeypatch.delenv('RVT_SCHED_LOWID', raising=False)
    assert S.fmt(30, 'Level') == 'L1 - Block 43'
    assert S.fmt(30, 'Count') == '30' and S.fmt(31, 'Level') == '31'
    monkeypatch.setenv('RVT_SCHED_LOWID', '0')
    assert S.fmt(30, 'Level') == '30'
