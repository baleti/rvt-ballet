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
