"""panel schedules on sheets (panelsched.prims) from a synthetic PanelScheduleView record: geometry, alignment, values, CKT numbering"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import panelsched

FT = 1 / 72.0 / 12.0       # one point in feet


def cell(col, text=None, h=None, v=None, flag=5, ctype=0, pid=None):
    st = {'m_horizontalAlignment': h, 'm_verticalAlignment': v, 'm_textSize': 9.0, 'm_flag': flag, 'm_fontName': 'Arial'}
    return {'m_column': col, 'm_text': text, 'm_cellType': ctype, 'm_paramId': pid, 'm_oTableCellStyle': st}


class F:
    def __init__(self, recs): self.r = recs
    def rec(self, i, *a): return self.r.get(i)
    def eid(self, x): return x


def test_header_label_value_and_ckt_numbers(monkeypatch):
    monkeypatch.setattr(panelsched, '_param_names', lambda: {-1140078: 'Panel Name'})
    head = {'m_rows': [{'m_dHeight': 0}, {'m_dHeight': 27 * FT}], 'm_cols': [{'m_dWidth': 0}, {'m_dWidth': 171 * FT}, {'m_dWidth': 100 * FT}],
            'm_oStyle': {'m_textSize': 9.0, 'm_horizontalAlignment': 0, 'm_verticalAlignment': 4},
            'm_tableCells': [{'m_arrCells': []}, {'m_arrCells': [cell(1, 'Branch Panel:', h=2), cell(2, ctype=2, pid=-1140078, flag=1, h=0)]}]}
    body = {'m_rows': [{'m_dHeight': 0}, {'m_dHeight': 40 * FT}, {'m_dHeight': 13.5 * FT}], 'm_cols': [{'m_dWidth': 0}, {'m_dWidth': 34 * FT}, {'m_dWidth': 34 * FT}],
            'm_oStyle': {'m_textSize': 9.0, 'm_horizontalAlignment': 1, 'm_verticalAlignment': 8},
            'm_tableCells': [{'m_arrCells': []}, {'m_arrCells': [cell(1, 'CKT', h=1, v=8), cell(2, 'CKT', h=1, v=8)]}]}
    view = {'fields': {'m_targetId': 77, 'm_oTableData': {'m_SectionData': [head, body]}}}
    inst = {'fields': {'m_scheduleId': 5, 'm_origin': {'m_xyz': [1.0, 2.0, 0.0]}, 'm_segments': [{'m_numberOfCircuitRows': 3}]}}
    out = panelsched.prims(F({5: view, 9: inst}), 9, {77: {'params': {'Panel Name': 'P109'}}})
    t = {p['text']: p for p in out if p['t'] == 'text'}
    assert t['Branch Panel:']['halign'] == 2 and t['Branch Panel:']['bold'] and abs(t['Branch Panel:']['origin'][0] - (1.0 + (171 - 1.8) * FT)) < 1e-9
    assert t['P109']['halign'] == 0 and not t['P109']['bold']
    nums = sorted(int(p['text']) for p in out if p['t'] == 'text' and p['text'].isdigit())
    assert nums == [1, 2, 3, 4, 5, 6]
    assert abs(t['Branch Panel:']['size'] - 9.0 * 19 / 18 * 0.72 * FT) < 1e-12


def test_circuit_cells_two_column_three_phase():
    heads = {'Circuit Description': [2, 13], 'Trip': [3, 12], 'Poles': [4, 11], 'A': [5], 'B': [7], 'C': [9]}
    circ = {1: {'Load Name': 'Receptacle', 'Rating': 20.0, 'Number of Poles': 1, 'Apparent Load Phase A': 3875.0},           # 360 VA
            7: {'Load Name': 'HVAC', 'Rating': 40.0, 'Number of Poles': 3, 'Apparent Load Phase A': 1.0, 'Apparent Load Phase B': 1.0, 'Apparent Load Phase C': 1.0},
            4: {'Load Name': 'Room 23', 'Rating': 20.0, 'Number of Poles': 1, 'Apparent Load Phase B': 10.763910416709722}}
    got = {(r, c): t for r, c, t, ha in panelsched.circuit_cells(circ, 21, heads)}
    assert got[(0, 2)] == 'Receptacle' and got[(0, 3)] == '20 A' and got[(0, 5)] == '360 VA'
    assert got[(1, 13)] == 'Room 23' and got[(1, 8)] == '1 VA'                       # slot 4: right side, row 1 (phase B), second B column
    assert got[(3, 2)] == 'HVAC' and got[(4, 2)] == '--' and got[(5, 4)] == '--'     # 3-pole circuit on rows 3..5


def test_merged_cell_cover():
    assert panelsched._cover({'m_coverRight': '1'}) == 1 and panelsched._cover({'m_coverRight': 0}) == 0
    assert panelsched._cover({'m_coverRight': 4294967295}) == 0 and panelsched._cover({}) == 0


VA = panelsched.VA_INTERNAL


class F2(F):
    def __init__(self, recs, classes): super().__init__(recs); self.c = classes
    def recs(self, cls): return [{'id': i, 'fields': {'m_name': n}} for i, n in self.c.items()] if cls == 'ElectricalLoadClassification' else []


def test_unit_text_power_and_current():
    assert panelsched.unit_text('Total Connected Apparent Power', 275340.61318122636) == '25580 VA'     # E301 P108: Revit prints 25580 VA
    assert panelsched.unit_text('Total Connected Current', 67.71) == '68 A'
    assert panelsched.unit_text('Mains', 200.0) == '200 A'
    assert panelsched.unit_text('Power Factor', 0.95) == '0.95' and panelsched.unit_text('Panel Name', 'P108') == 'P108'


def test_load_classes_from_panel_map_and_summary_cells():
    lc = [(566466, {'first': 566466, 'second': {'first': 20000 * VA, 'second': 20000 * VA}}),
          (566470, {'first': 566470, 'second': {'first': 0.0, 'second': 0.0}}),
          (614220, {'first': 614220, 'second': {'first': 2070 * VA, 'second': 4140 * VA}})]      # stored (demand, connected): RVT_PANEL_LCSWAP
    f = F2({1: {'fields': {'m_pDesignPropManager': {'m_LCLoadMap': lc}}}}, {566466: 'HVAC', 566470: 'Other', 614220: 'Receptacle'})
    cls = panelsched.load_classes(f, 1)
    assert [c[0] for c in cls] == ['HVAC', 'Other', 'Receptacle']
    heads = {'Load Classification': [1], 'Connected Load': [2], 'Demand Factor': [3], 'Estimated Demand': [4]}
    got = {(r, c): t for r, c, t, ha in panelsched.class_cells(heads, cls)}
    assert got[(2, 1)] == 'HVAC' and got[(2, 2)] == '20000 VA' and got[(2, 3)] == '100.00%' and got[(2, 4)] == '20000 VA'
    assert got[(3, 3)] == '0.00%'                                  # nothing connected: Revit prints 0.00% (EL1 'Power 0 VA 0.00% 0 VA')
    assert got[(4, 3)] == '50.00%' and got[(4, 4)] == '2070 VA'


def test_panel_totals_phase_true_load_and_three_phase_current():
    params = {10: {'class': 'RbsElectricalSystem', 'params': {'Panel': 'P109', 'Start Slot': 1, 'True Load Phase A': 6757 * VA, 'Apparent Current Phase A': 56.4}},
              11: {'class': 'RbsElectricalSystem', 'params': {'Panel': 'P109', 'Start Slot': 5, 'True Load Phase A': 76 * VA, 'Apparent Load Phase A': 80 * VA, 'Apparent Current Phase A': 0.67}},
              84111: {'params': {'Line to Line Voltage': 161518, 'Phase': 1}}, 161518: {'params': {'Actual Voltage': 208 * VA}}}
    f = F({1: {'fields': {'m_pDesignPropManager': {'m_dApparentLoad': 24396 * VA, 'm_dDemandLoad': 24396 * VA}}}})
    t = panelsched.panel_totals(f, 1, params, {'Panel Name': 'P109', 'Distribution System': 84111})
    assert round(t['Apparent Load Phase A'] / VA) == 6833                 # true load: the 80 VA lighting circuit at power factor 0.95 counts 76 (Revit P109 phase C)
    assert round(t['Total Connected Current']) == 68 and round(t['Total Estimated Demand Current']) == 68
    assert abs(t['Current Phase A'] - 57.07) < 1e-9 and t['Apparent Load Phase B'] == 0


def test_panel_header_from_type_feeder_and_distribution_system():
    params = {84111: {'params': {'Phase': 1, 'Wires': 4}}, 1403414: {'params': {'Mounting|String': 'Recessed', 'Enclosure|String': 'Type 1', 'Mains|Double': 100.0}}}
    pv = {'Panel Name': 'P108', 'Panel': 'MB13', 'Distribution System': 84111, 'Type Id': 1403414, 'Mains': 200.0}
    t = panelsched.panel_totals(F({}), 1, params, pv)
    assert t['Supply From'] == 'MB13' and t['Number of Phases'] == 3 and t['Number of Wires'] == 4
    assert t['Mounting'] == 'Recessed' and t['Enclosure'] == 'Type 1' and 'Mains' not in t          # the instance's own Mains (200 A) wins over the type's


def test_switchboard_one_row_per_slot():
    heads = {'CKT': [1], 'Circuit Description': [2], '# of Poles': [3], 'Frame Size': [4], 'Trip Rating': [5], 'Load': [6]}
    circ = {1: {'Load Name': 'P406', 'Number of Poles': 3, 'Frame': 400.0, 'Rating': 100.0, 'Apparent Load': 16190 * VA},
            2: {'Load Name': 'P407', 'Number of Poles': 3, 'Frame': 400.0, 'Rating': 100.0, 'Apparent Load': 14419 * VA}, 13: {'Load Name': 'X'}}
    got = {(r, c): t for r, c, t, ha in panelsched.switchboard_cells(circ, 12, heads)}
    assert got[(0, 2)] == 'P406' and got[(0, 3)] == '3' and got[(0, 4)] == '400 A' and got[(0, 5)] == '100 A' and got[(0, 6)] == '16190 VA'
    assert got[(1, 2)] == 'P407' and not any(r >= 12 for r, c in got)        # slot 13 is outside a 12-slot switchboard


def test_switchboard_body_rows_and_numbers(monkeypatch):
    monkeypatch.setattr(panelsched, '_param_names', lambda: {})
    body = {'m_rows': [{'m_dHeight': 0}, {'m_dHeight': 40 * FT}, {'m_dHeight': 13.5 * FT}, {'m_dHeight': 13.5 * FT}],
            'm_cols': [{'m_dWidth': 0}, {'m_dWidth': 34 * FT}, {'m_dWidth': 100 * FT}],
            'm_oStyle': {'m_textSize': 9.0, 'm_horizontalAlignment': 1, 'm_verticalAlignment': 8},
            'm_tableCells': [{'m_arrCells': []}, {'m_arrCells': [cell(1, 'CKT', h=1, v=8), cell(2, 'Circuit Description', h=1, v=8)]}, {'m_arrCells': []},
                             {'m_arrCells': [cell(1, 'Legend:')]}]}
    view = {'fields': {'m_targetId': 77, 'm_oTableData': {'m_SectionData': [{'m_rows': [], 'm_cols': []}, body], 'm_numberOfSlots': 12, 'm_scheduleType': 1}}}
    inst = {'fields': {'m_scheduleId': 5, 'm_origin': {'m_xyz': [0.0, 0.0, 0.0]}, 'm_segments': [{'m_numberOfCircuitRows': 21}]}}
    out = panelsched.prims(F({5: view, 9: inst}), 9, {77: {'params': {'Panel Name': 'MB23'}}})
    nums = sorted(int(p['text']) for p in out if p['t'] == 'text' and p['text'].isdigit())
    assert nums == list(range(1, 13))                                   # 12 slots -> 12 rows numbered 1..12 (a panelboard would get 6 rows)
    leg = [p for p in out if p['t'] == 'text' and p['text'] == 'Legend:'][0]
    assert abs(leg['origin'][1] - (-(40 + 13 * 13.5) + 1.8) * FT) < 1e-9          # Legend row after 12 circuit rows (section valign 8: bottom + pad)


def test_load_classes_follow_view_order():
    # Revit 2024 Snowdon Electrical E300-E307: rows in the schedule view's m_elemArrLoadClassifications order ('Power' after 'Receptacle')
    from rvtsheets import panelsched as P

    class F:
        def eid(self, x): return x
        def recs(self, cls): return [{'id': i, 'fields': {'m_name': n}} for i, n in ((1, 'HVAC'), (2, 'Other'), (3, 'Receptacle'), (4, 'Power'), (5, 'Zeta'))]
        def rec(self, i, cls=None):
            return {'fields': {'m_pDesignPropManager': {'m_LCLoadMap': [{'first': k, 'second': {'first': 1.0, 'second': 1.0}} for k in (4, 3, 2, 1, 5)]}}}
    vf = {'m_oTableData': {'obj': {'x': [{'m_elemArrLoadClassifications': [1, 2, 3, 4]}]}}}
    assert [n for n, c, d in P.load_classes(F(), 9, P.class_order(F(), vf))] == ['HVAC', 'Other', 'Receptacle', 'Power', 'Zeta']
    assert [n for n, c, d in P.load_classes(F(), 9)] == ['HVAC', 'Other', 'Power', 'Receptacle', 'Zeta']


def test_circuit_zero_phase_load_prints_0_va(monkeypatch):
    """a circuit whose load on its row's phase is exactly 0 prints '0 VA' (Revit 2024 PDF Snowdon E300 / E301 / E306); a missing value stays blank"""
    heads = {'Circuit Description': [2, 13], 'Trip': [3, 12], 'Poles': [4, 11], 'A': [5], 'B': [7], 'C': [9]}
    circ = {1: {'Load Name': 'Solar PV', 'Rating': 20.0, 'Number of Poles': 1, 'Apparent Load Phase A': 0.0},
            2: {'Load Name': 'Spare', 'Rating': 20.0, 'Number of Poles': 1}}
    monkeypatch.delenv('RVT_PANEL_ZEROVA', raising=False)
    got = {(r, c): t for r, c, t, ha in panelsched.circuit_cells(circ, 21, heads)}
    assert got[(0, 5)] == '0 VA' and (0, 6) not in got
    monkeypatch.setenv('RVT_PANEL_ZEROVA', '0')
    got = {(r, c): t for r, c, t, ha in panelsched.circuit_cells(circ, 21, heads)}
    assert (0, 5) not in got


def test_vertical_merge_moves_bottom_rule(monkeypatch):
    """Snowdon E301 footer: 'Notes:' (no bottom rule), then a cell merged over two rows (m_coverBottom 1; the covered cell m_coverTop -1 with a
    top rule in its style): Revit prints one box, no rule between the merged rows, the merged cell's bottom rule at the last row"""
    L = -2000042
    def c(col, t, b, l, r, cb=0, ct=0):
        return {'m_column': col, 'm_coverBottom': cb, 'm_coverTop': ct, 'm_oTableCellStyle':
                {'m_borderTopLineStyle': t, 'm_borderBottomLineStyle': b, 'm_borderLeftLineStyle': l, 'm_borderRightLineStyle': r}}
    rows = [[c(1, L, -1, L, L)], [c(1, -1, L, L, L, cb=1)], [c(1, L, -1, L, L, ct=4294967295)]]
    monkeypatch.delenv('RVT_PANEL_VMERGE', raising=False)
    b = panelsched.cell_borders(F({}), rows)
    assert b[(1, 1)][1] is False and b[(2, 1)][0] is False      # no rule between the merged rows
    assert b[(2, 1)][1] is True                                    # the merged cell's bottom rule at its last row
    monkeypatch.setenv('RVT_PANEL_VMERGE', '0')
    b = panelsched.cell_borders(F({}), rows)
    assert b[(1, 1)][1] is True


def test_load_class_pair_is_demand_connected(monkeypatch):
    # Revit 2024 PDF Snowdon E300: 'Receptacle 83700 VA 55.97% 46850 VA' (NEC 10 kVA + 50 %) from the stored pair (46850, 83700)
    lc = [(5, {'first': 5, 'second': {'first': 46850 * VA, 'second': 83700 * VA}})]
    f = F2({1: {'fields': {'m_pDesignPropManager': {'m_LCLoadMap': lc}}}}, {5: 'Receptacle'})
    monkeypatch.delenv('RVT_PANEL_LCSWAP', raising=False)
    (n, con, dem), = panelsched.load_classes(f, 1)
    assert round(con / VA) == 83700 and round(dem / VA) == 46850
    monkeypatch.setenv('RVT_PANEL_LCSWAP', '0')
    (n, con, dem), = panelsched.load_classes(f, 1)
    assert round(con / VA) == 46850


def test_fit_cuts_at_the_cell_edge_without_space(monkeypatch):
    # Revit 2024 PDF Snowdon E302 / E304, 205.2 pt cells, text size 9 (printed 9.5 pt Arial)
    W = 205.2 / 864.0
    monkeypatch.delenv('RVT_PANEL_FITEDGE', raising=False)
    assert panelsched._fit('Lighting - Dwelling Unit Two Story Studio Unit-1 406-1', W, 9.0, "Arial", False) == 'Lighting - Dwelling Unit Two Story Studio Unit-...'
    assert panelsched._fit('Lighting - Dwelling Unit Live/Work Loft Unit-1 405-1', W, 9.0, "Arial", False) == 'Lighting - Dwelling Unit Live/Work Loft Unit-1...'
    monkeypatch.setenv('RVT_PANEL_FITEDGE', '0')
    assert panelsched._fit('Lighting - Dwelling Unit Live/Work Loft Unit-1 405-1', W, 9.0, "Arial", False) == 'Lighting - Dwelling Unit Live/Work Loft Unit-1 ...'
