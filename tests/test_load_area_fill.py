"""Revit 2024 electrical load areas (RoomElem, category Electrical Load Areas) are filled in plans with the solid projection fill of the
view filter that matches their area based load (ZoneElement, Electrical Analytical Loads) by 'Area Based Load Type'
(Snowdon Electrical 2024 E010 'Power Distribution Design' plans: P .515 -> .706, R .278 -> .592 against Revit's PDF)"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.filters import FilterEval
from rvtsheets import viewdraw

LOAD, AREA, TYPE = 1644490, 1656273, 1655390
LOAD2, AREA2, TYPE2 = 1647813, 1646260, 1655389
RULE = {'op': 'LogicalAnd', 'inverted': 0, 'children': [{'op': 'params', 'children': [
    {'rule': 'FilterElementIdRule', 'param': -1153533, 'param_name': 'Area Based Load Type', 'evaluator': 'FilterNumericEquals', 'rulevalue': TYPE}]}]}
FILTER = {'name': 'Power Distribution Design - Residential', 'categories': [-2001020], 'rules': RULE}


class _F:
    def rec(self, i, *a):
        if i == LOAD: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_idElectricalLoadZoneType': TYPE, 'm_eLoadType': 1}}]}}}}
        if i == AREA: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_areaBasedLoadIds': [LOAD], 'm_cachedBoundary': []}}]}}}}
        if i == AREA2: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_areaBasedLoadIds': [LOAD, LOAD2]}}]}}}}
        if i == LOAD2: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_idElectricalLoadZoneType': TYPE2}}]}}}}
        return None
    def params(self): return {LOAD: {'class': 'ZoneElement', 'params': {'Name': 'Residence 403'}}, LOAD2: {'class': 'ZoneElement', 'params': {}}}


class _Dec:
    f = _F()


FILTER2 = dict(FILTER, rules={'op': 'LogicalAnd', 'children': [dict(RULE['children'][0], children=[dict(RULE['children'][0]['children'][0], rulevalue=TYPE2)])]})
DOC = {'filters': {7: FILTER, 8: FILTER2}, 'categories': {}, 'fill_patterns': {20: {'solid': True}}}
VIEW = {'id': 1, 'kind': 'plan', 'filters': [{'filter': 7, 'visible': True, 'enabled': True,
                                             'overrides': {'surf_fg_pattern': 20, 'surf_fg_color': [207, 234, 21]}},
                                            {'filter': 8, 'visible': True, 'enabled': True,
                                             'overrides': {'surf_fg_pattern': 20, 'surf_fg_color': [207, 184, 152]}}]}


def test_area_based_load_type_value():
    fe = FilterEval(_Dec(), DOC)
    assert fe.value(LOAD, RULE['children'][0]['children'][0]) == TYPE
    assert fe.matches(FILTER, LOAD, -2001020)
    os.environ['RVT_ABL_TYPE'] = '0'
    try: assert not fe.matches(FILTER, LOAD, -2001020)
    finally: os.environ.pop('RVT_ABL_TYPE')


def _drawer():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.f = _F(); d.doc = DOC; d.fe = FilterEval(_Dec(), DOC); d.stats = collections.Counter()
    class _V:
        def effective(self, v): return v
    d.vis = _V()
    return d


def test_load_area_fill_colour():
    d = _drawer()
    assert d._load_area_fill(AREA, VIEW) == ([207, 234, 21], 20) and d.stats['load_area_fill'] == 1
    assert d._load_area_fill(AREA2, VIEW) == ([207, 184, 152], 20)            # two loads: the later one (circulation) shows
    v2 = dict(VIEW, filters=[dict(VIEW['filters'][0], overrides={'surf_fg_pattern': 20, 'surf_fg_color': [207, 234, 21], 'surf_fg_visible': False})])
    assert d._load_area_fill(AREA, v2) is None
    os.environ['RVT_LOAD_AREA_FILL'] = '0'
    try: assert d._load_area_fill(AREA, VIEW) is None
    finally: os.environ.pop('RVT_LOAD_AREA_FILL')


def test_boundaries_under_fill():
    d = _drawer()
    class _I: info = {5: {'cat': -2001033}, 6: {'cat': -2000011}}
    class _V: info = _I()
    d.vis = _V()
    P = [{'layer': 'symbolic', 'elem': 5}, {'layer': 'symbolic', 'elem': 6}]
    d._load_boundaries_under(P); assert [p['layer'] for p in P] == ['symbolic', 'symbolic']      # no filled load area in the view: unchanged
    d.stats['load_area_fill'] = 1
    d._load_boundaries_under(P); assert [p['layer'] for p in P] == ['underlay', 'symbolic']


def test_schedule_value_area_based_load_type():
    """the Electrical Analytical Load Schedule groups by Area Based Load Type: the cell value comes from the record cell"""
    from rvtsheets import schedule
    from rvtsheets.filters import area_based_load_type, ABL_TYPE_PARAM
    assert area_based_load_type(_F(), AREA) is None
    s = schedule.Schedules.__new__(schedule.Schedules); s.f = _F()
    s._raw = lambda eid: {}; s._type_params = lambda eid: {}
    assert s.value(LOAD, {'param': ABL_TYPE_PARAM, 'pname': 'Area Based Load Type'}, {}) == TYPE


def test_load_area_3d_floor_outline(monkeypatch):
    """3D views: only the floor outline of the 8 ft load area volume, heavy (Revit 2024 PDF Snowdon Electrical E000: 1.8 pt)"""
    import types
    import numpy as np
    box = []
    for z in (0.0, 8.0):                                            # top and bottom of a 10 x 4 box (two triangles each) plus one side
        box += [[[0, 0, z], [10, 0, z], [10, 4, z]], [[0, 0, z], [10, 4, z], [0, 4, z]]]
    box += [[[0, 0, 0], [10, 0, 0], [10, 0, 8]]]
    monkeypatch.setitem(sys.modules, 'rvt_elemmesh', types.SimpleNamespace(element_mesh=lambda g, e: {'tris': box}))
    d = _drawer(); d.f = types.SimpleNamespace(g=None)
    res = types.SimpleNamespace(line=lambda *a, **k: {'w': 0.1, 'rgb': [0, 0, 0], 'dash': None})
    P = d._load_area_fill.__self__.load_area_outline(AREA, np.zeros(3), np.eye(3), res)
    assert len(P) == 1 and P[0]['t'] == 'line' and abs(P[0]['style']['w'] - 0.635) < 1e-9
    xs = np.asarray(P[0]['pts']); assert len(xs) == 5 and xs[:, 0].max() == 10 and xs[:, 1].max() == 4
