"""space / room schedules (Revit 2024 PDF Snowdon HVAC M002 'Space Schedule'): Level given by name sorts by the level's elevation, rooms / spaces
without a computed area print 'Not Enclosed'"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.schedule import Schedules, ROOM_AREA


class F:
    def __init__(self, recs): self.r = recs
    def rec(self, i, *a): return self.r.get(i)
    def eid(self, x): return x


def _sc(params, recs=None):
    sc = Schedules.__new__(Schedules)
    sc.params = lambda: params; sc.f = F(recs or {})
    sc.value = lambda eid, fd, named: named.get(fd['pname'])
    sc._raw = lambda eid: {}; sc._raw_has = lambda eid, pid: False
    sc.fmt = lambda v, pname='': '' if v is None else str(v)
    return sc


def test_level_elevations_by_name():
    P = {1: {'class': 'Level', 'params': {'Name': 'Parking', 'Elevation': -16.9}}, 2: {'class': 'Level', 'params': {'Name': 'L1 - Block 35', 'Elevation': -5.9}},
         3: {'class': 'RoomElem', 'params': {'Name': 'Cafe'}}}
    assert _sc(P).level_elevations() == {'Parking': -16.9, 'L1 - Block 35': -5.9}


def test_not_enclosed_area():
    fd = {'param': ROOM_AREA, 'pname': 'Area', 'heading': 'Area'}
    sc = _sc({}, {7: {'class': 'RoomElem'}, 8: {'class': 'FamilyInstance'}})
    assert sc.cell_text(7, fd, {}) == 'Not Enclosed'
    assert sc.cell_text(7, fd, {'Area': 12.5}) == '12.5'
    assert sc.cell_text(8, fd, {}) == ''
