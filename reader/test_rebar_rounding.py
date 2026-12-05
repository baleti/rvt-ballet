"""Rebar total bar length rounding (ReinforcementSettings.m_roundingData): synthetic records, no corpus file needed."""
import rvt_params as P

def _rec(items, **extra):
    rd = {'m_items': [{'obj': dict(m_segmentLengthRounding=10.0, m_totalLengthRounding=t, m_segmentLengthRoundingMethod=0, m_totalLengthRoundingMethod=m)} for t, m in items]}
    rd.update(extra)
    return {1: {'class': 'ReinforcementSettings', 'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': {'m_roundingData': rd}}]}}}}}

def test_old_display_unit_mm():
    assert abs(P._rebar_total_rounding(_rec([(10.0, 0)], m_displayUnitType=2)) - 10 / 304.8) < 1e-12

def test_new_unit_type_id():
    assert P._rebar_total_rounding(_rec([(10.0, 0)], m_unitTypeId={'m_typeId': 'autodesk.unit.unit:millimeters-1.0.1'}))

def test_no_cell_list_means_no_rounding():
    assert P._rebar_total_rounding({1: {'class': 'ReinforcementSettings', 'fields': {'m_cellList': None}}}) is None

def test_unknown_unit_or_method_not_guessed():
    assert P._rebar_total_rounding(_rec([(10.0, 0)], m_displayUnitType=5)) is None
    assert P._rebar_total_rounding(_rec([(10.0, 1)], m_displayUnitType=2)) is None
