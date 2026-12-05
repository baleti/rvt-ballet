"""Sheets schedule leaves out the internal sheet a group type owns (m_unplacedOwnerId set); synthetic records only."""
import sys, types
from test_schedule import modules, sched  # noqa: F401  (fixtures)


class F:
    def __init__(self, recs): self.recs = recs
    def rec(self, i): return self.recs.get(i)
    def eid(self, v): return -1 if v is None or v >= 1 << 63 else v


def setup(sched, monkeypatch):
    sheetmod = types.ModuleType('_schedule_tests.sheet'); sheetmod.SHEET_FIELDS = {}
    monkeypatch.setitem(sys.modules, sheetmod.__name__, sheetmod)
    sched.f = F({1: {'fields': {'m_unplacedOwnerId': (1 << 64) - 1}}, 2: {'fields': {'m_unplacedOwnerId': 77}}, 3: {'fields': {}}})
    sched.doc = {'sheets': {1: {'id': 1, 'sheetNumber': 'M106', 'name': 'L6'}, 2: {'id': 2, 'sheetNumber': 'M107', 'name': 'Unnamed'},
                            3: {'id': 3, 'sheetNumber': 'M200', 'name': 'Sections'}}}
    return {'category': -2003100, 'fields': [{'pname': 'Sheet Number', 'heading': 'Number'}]}


def test_group_owned_sheet_not_listed(sched, monkeypatch):
    d = setup(sched, monkeypatch); monkeypatch.delenv('RVT_SCHED_SHEETLIST', raising=False)
    assert sched.rows(d) == [['M106'], ['M200']]


def test_flag_off_lists_every_sheet(sched, monkeypatch):
    d = setup(sched, monkeypatch); monkeypatch.setenv('RVT_SCHED_SHEETLIST', '0')
    assert sched.rows(d) == [['M106'], ['M107'], ['M200']]


def test_sheets_sorted_and_grouped_by_schedule_fields(sched, monkeypatch):
    """2024 Snowdon Site G100 'Sheet Index' (Revit PDF): sort 'Sheet Sort', group 'Sheet Group' (flags 2), then number:
    'General' G001 G100, 'Architectural' A101 (flat number order A101 G001 G100 without RVT_SCHED_SHEETSORT / RVT_SCHED_GROUPANY)"""
    d = setup(sched, monkeypatch); sched.f = F({})
    sched.doc = {'sheets': {1: {'id': 1, 'sheetNumber': 'A101', 'name': 'Site Plan'}, 2: {'id': 2, 'sheetNumber': 'G100', 'name': 'Cover'},
                            3: {'id': 3, 'sheetNumber': 'G001', 'name': 'Learn'}}}
    vals = {1: {'Sheet Sort': 2, 'Sheet Group': 'Architectural'}, 2: {'Sheet Sort': 1, 'Sheet Group': 'General'}, 3: {'Sheet Sort': 1, 'Sheet Group': 'General'}}
    sched._params = {i: {'params': v} for i, v in vals.items()}
    monkeypatch.setattr(type(sched), 'value', lambda self, eid, fd, p: p.get(fd['heading']), raising=False)
    d.update({'fields': [{'pname': 'Sheet Number', 'heading': 'Number'}], 'field_ids': [0, 1, 2],
              'all_fields': [{'pname': 'Sheet Number', 'heading': 'Number'}, {'pname': None, 'heading': 'Sheet Sort'}, {'pname': None, 'heading': 'Sheet Group'}],
              'sort': [(1, 0), (2, 0), (0, 0)], 'gflags': [0, 2, 0], 'grand': (0, 0, 0, '')})
    for k in ('RVT_SCHED_SHEETSORT', 'RVT_SCHED_GROUPANY', 'RVT_SCHED_GROUPS', 'RVT_SCHED_GHEADER', 'RVT_SCHED_SHEETLIST'): monkeypatch.delenv(k, raising=False)
    assert [r[0] for r in sched.rows(d)] == ['General', 'G001', 'G100', 'Architectural', 'A101']
    monkeypatch.setenv('RVT_SCHED_SHEETSORT', '0')
    assert [r[0] for r in sched.rows(d)] == ['A101', 'G001', 'G100']
