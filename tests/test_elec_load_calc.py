"""area based electrical loads: Power Density, Area, Apparent Load, Voltage, Phases, Current, Supply From are calculated from the load cell,
its load type, its load areas and its supply node (Revit 2024 PDF Snowdon Electrical E010: 'Tenant 102 - Lower Level' 20.00 W/ft², 1427 SF,
28543 VA, 208 V, 3, 79 A, TP102)"""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import elecload
from rvtsheets.elecload import load_values, POWER_DENSITY, AREA, APPARENT_LOAD, VOLTAGE, PHASES, CURRENT, SUPPLY_FROM, K_SI

LOAD, TYPE, NODE, AREA_EL = 10, 11, 12, 13


class _F:
    def rec(self, i):
        if i == LOAD: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_loadcaseMap': []}}, {'obj': {
            'm_dVoltage': 208 * K_SI, 'm_idElectricalLoadZoneType': TYPE, 'm_zoneEquipmentId': NODE, 'm_nPhases': 3}}]}}}}
        return None
    def recs(self, c): return [{'id': AREA_EL, 'fields': {'m_cellList': "{'m_areaBasedLoadIds': [EID(%d)], 'm_cachedBoundary': []}" % LOAD}}] if c == 'RoomElem' else []
    def params(self): return {TYPE: {'params': {'Power Density': 20 * K_SI}}, NODE: {'params': {'Name': 'TP102'}}}


def test_load_values(monkeypatch):
    monkeypatch.delenv('RVT_ELEC_LOAD_CALC', raising=False)
    monkeypatch.setattr(elecload, '_area_sf', lambda f, a: 1427.17)
    v = load_values(_F(), LOAD)
    assert v[POWER_DENSITY] == '20.00 W/ft²' and v[AREA] == 1427.17 and v[APPARENT_LOAD] == '28543 VA'
    assert v[VOLTAGE] == '208 V' and v[PHASES] == 3 and v[CURRENT] == '79 A' and v[SUPPLY_FROM] == 'TP102'
    monkeypatch.setenv('RVT_ELEC_LOAD_CALC', '0')
    assert load_values(_F(), LOAD) == {}


NODE, UP = 20, 21


class _FN(_F):
    def rec(self, i):
        if i == NODE: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_downstreamNodeIds': [5]}}, {'obj': {
            'm_numberOfPhases': 3, 'm_dVoltage': 208 * K_SI, 'm_dRating': 1200.0}}, {'obj': {'m_upstreamNodeIds': [UP]}}]}}}}
        if i == 30: return {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_numberOfPhases': 3, 'm_dVoltage': 208 * K_SI, 'm_dPowerFactor': 1.0,
            'm_dTrueLoad': 15000 * K_SI, 'm_eLoadType': 0, 'm_idLoadClassification': 77}}, {'obj': {'m_upstreamNodeIds': [2 ** 64 - 1]}}]}}}}
        return super().rec(i)
    def params(self): return {UP: {'params': {'Name': 'SWITCHBOARD'}}, NODE: {'params': {'Name': 'MAIN1', 'Total Connected Apparent Power': 572042 * K_SI}}}


def test_bus_and_equipment_values(monkeypatch):
    """bus nodes (E010 bus schedule MAIN1: SWITCHBOARD 208 V 3 1588 A 1200 A) and equipment loads (ELEV1 15000 VA 42 A; no supply -> <None>)"""
    from rvtsheets.elecload import NODE_VOLTAGE, CURRENT_RATING, TOTAL_CURRENT, LOAD_TYPE, LOAD_CLASS
    monkeypatch.delenv('RVT_ELEC_LOAD_CALC', raising=False)
    v = load_values(_FN(), NODE)
    assert v[SUPPLY_FROM] == 'SWITCHBOARD' and v[NODE_VOLTAGE] == '208 V' and v[PHASES] == 3
    assert v[CURRENT_RATING] == '1200 A' and v[CURRENT_RATING].raw == 1200.0 and v[TOTAL_CURRENT] == '1588 A'
    e = load_values(_FN(), 30)
    assert e[APPARENT_LOAD] == '15000 VA' and e[CURRENT] == '42 A' and e[SUPPLY_FROM] == '<None>' and e[LOAD_TYPE] == 'Equipment Load' and e[LOAD_CLASS] == 77


def test_node_name_from_strname(monkeypatch):
    """analytical nodes print m_strName, not their stale 'Name' parameter (E010: parameter MB03, Revit prints MB13)"""
    from rvtsheets.elecload import node_name
    monkeypatch.delenv('RVT_NODE_STRNAME', raising=False)
    f = types.SimpleNamespace(rec=lambda i: {'class': 'MEPAnalyticalDistributionNode', 'fields': {'m_strName': 'MB13'}} if i == 5 else {'class': 'SWall', 'fields': {}})
    assert node_name(f, 5) == 'MB13' and node_name(f, 6) is None
    monkeypatch.setenv('RVT_NODE_STRNAME', '0'); assert node_name(f, 5) is None
