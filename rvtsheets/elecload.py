"""calculated parameters of Revit 2024 area based electrical loads (ZoneElement, category Electrical Analytical Loads), which the file does not
store as parameter values: Revit's 'Electrical Analytical Load Schedule' (Snowdon Electrical E010, Revit 2024 PDF) prints them as

  Power Density  20.00 W/ft²   load type (ElectricalLoadZoneType) 'Power Density', internal W/m² / 10.7639
  Area           2584 SF       plan area of the load areas (RoomElem, Electrical Load Areas) whose m_areaBasedLoadIds list the load
  Apparent Load  51676 VA      density x area (unrounded area: 20 x 2583.8)
  Voltage        208 V         cell m_dVoltage, internal / 10.7639
  Phases         3             cell m_nPhases
  Current        143 A         VA / (V x sqrt 3) for 3 phases, VA / V otherwise
  Supply From    TP108         name of the cell's m_zoneEquipmentId (MEPAnalyticalDistributionNode)

RVT_ELEC_LOAD_CALC=0 switches it off."""
import math
import os
import re

POWER_DENSITY, AREA, APPARENT_LOAD, VOLTAGE, PHASES, CURRENT, SUPPLY_FROM = -1153532, -1153551, -1140004, -1140002, -1140147, -1153118, -1153541
CALC_PARAMS = (POWER_DENSITY, AREA, APPARENT_LOAD, VOLTAGE, PHASES, CURRENT, SUPPLY_FROM)
K_SI = 10.763910416709722            # internal electrical units (per square metre) -> per square foot / internal voltage -> volts


class Num(str):
    """cell text that keeps its unrounded value: column totals add the raw values (Revit: 649811 VA, the sum of the rounded cells is 649810)"""
    def __new__(cls, text, raw):
        o = str.__new__(cls, text); o.raw = raw
        return o


def _cell(f, eid):
    r = f.rec(eid)
    m = (r or {}).get('fields', {}).get('m_cellList') if r else None
    cells = ((m or {}).get('obj', m) or {}).get('m_cells') or [] if isinstance(m, dict) else []
    for c in cells:
        o = c.get('obj', c) if isinstance(c, dict) else {}
        if 'm_dVoltage' in o or 'm_idElectricalLoadZoneType' in o: return o
    return None


def _ids(x):
    return [int(i) for i in re.findall(r'(?:EID\()?(\d+)\)?', str(x))]


def _area_sf(f, aid):
    """plan area (square feet) of a load area: the lowest flat faces of its volume"""
    try:
        import numpy as np
        import rvt_elemmesh as E
        T = np.asarray(E.element_mesh(f.g, aid).get('tris') or [], float).reshape(-1, 3, 3)
        if not len(T): return 0.0
        low = T[:, :, 2].min(); fl = T[(np.abs(T[:, :, 2] - low) < 1e-3).all(1)]
        a = fl[:, 1, :2] - fl[:, 0, :2]; b = fl[:, 2, :2] - fl[:, 0, :2]
        return float(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2)
    except Exception: return 0.0


def _areas_by_load(f):
    c = getattr(f, '_elec_areas', None)
    if c is None:
        c = {}
        for r in f.recs('RoomElem') or []:
            s = str((r.get('fields') or {}).get('m_cellList'))
            m = re.search(r"'m_areaBasedLoadIds': \[([^\]]*)\]", s)
            if m:
                for lid in _ids(m.group(1)): c.setdefault(lid, []).append(r['id'])
        try: f._elec_areas = c
        except Exception: pass
    return c


def load_values(f, eid):
    """{param id: value} of the calculated load parameters, {} for anything that is not an area based load"""
    if os.environ.get('RVT_ELEC_LOAD_CALC', '1') != '1': return {}
    memo = f.__dict__.setdefault('_elec_load_vals', {}) if hasattr(f, '__dict__') else {}
    if eid in memo: return memo[eid]
    out = {}
    cell = _cell(f, eid)
    if cell is not None and cell.get('m_idElectricalLoadZoneType') is not None:
        P = lambda i: ((f.params().get(i) or {}).get('params') or {})
        tid = (_ids(cell.get('m_idElectricalLoadZoneType')) or [None])[0]
        pd = P(tid).get('Power Density') if tid else None
        area = sum(_area_sf(f, a) for a in _areas_by_load(f).get(eid, []))
        volts = (cell.get('m_dVoltage') or 0.0) / K_SI
        ph = cell.get('m_nPhases')
        if isinstance(pd, (int, float)):
            d = pd / K_SI; out[POWER_DENSITY] = '%.2f W/ft²' % d
            if area:
                va = d * area; out[APPARENT_LOAD] = Num('%d VA' % round(va), va)
                if volts: out[CURRENT] = '%d A' % round(va / (volts * (math.sqrt(3) if ph == 3 else 1.0)))
        if area: out[AREA] = area
        if volts: out[VOLTAGE] = '%d V' % round(volts)
        if isinstance(ph, int): out[PHASES] = ph
        sup = (_ids(cell.get('m_zoneEquipmentId')) or [None])[0]
        nm = P(sup).get('Name') if sup and sup < 2 ** 31 else None
        if nm: out[SUPPLY_FROM] = nm
    memo[eid] = out
    return out
