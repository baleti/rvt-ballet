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
