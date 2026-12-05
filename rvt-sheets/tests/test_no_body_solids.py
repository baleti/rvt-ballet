"""plans / sections draw no body for shaft openings (voids) or for the forms of in-place MASS families, and curtain walls do not occlude
(2021 Technical school 'Section Through Main Stair': the 'Main Building' mass extrusion and a shaft opening capped the whole section, A2 R .680 -> .857)"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw

MASS_FORM, FURN_FORM, SHAFT, WALL, MASS_FAM, FURN_FAM = 10, 11, 12, 13, 20, 21


class _F:
    def eid(self, x): return x
    def rec(self, i):
        return {MASS_FORM: {'fields': {'m_famId': MASS_FAM}}, FURN_FORM: {'fields': {'m_famId': FURN_FAM}},
                MASS_FAM: {'fields': {'m_categoryId': -2003400}}, FURN_FAM: {'fields': {'m_categoryId': -2000080}}}.get(i)


def _drawer():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer); d.f = _F(); d.stats = collections.Counter()
    info = {MASS_FORM: {'cls': 'ExtrusionElem'}, FURN_FORM: {'cls': 'ExtrusionElem'}, SHAFT: {'cls': 'ShaftOpening'}, WALL: {'cls': 'SWall'}}
    d.vis = type('V', (), {'info': type('I', (), {'info': info})()})()
    return d


def test_no_body_solid():
    d = _drawer()
    assert d._no_body_solid(MASS_FORM) and d._no_body_solid(SHAFT)
    assert not d._no_body_solid(FURN_FORM) and not d._no_body_solid(WALL)
