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
