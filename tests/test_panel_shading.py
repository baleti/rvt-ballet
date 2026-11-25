"""panel schedules: inactive phase load shading and the template's own circuit row heights (Revit 2024 PDF Snowdon Electrical E304)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.panelsched import phase_shading, circuit_row_heights


def _c(text, col, cover=1):
    return {'obj': {'m_text': text, 'm_column': col, 'm_coverRight': cover}, 'ptr': 1}


def test_inactive_phase_cells_grey(monkeypatch):
    cells = [[], [_c('A', 1), _c('B', 3), _c('C', 5)]]
    xs = [0, 1, 2, 3, 4, 5, 6, 7]
    out = phase_shading(cells, [0.0, 1.0, 1.0, 1.0, 1.0, 1.0], xs, 10.0, 4, 14211288, 9)
    assert len(out) == 8 and all(p['color'] == [216, 216, 216] for p in out)
    xs_row0 = sorted(p['loops'][0][0][0] for p in out[:2]); assert xs_row0 == [3, 5]          # row 0 is on A: B and C grey
    xs_row1 = sorted(p['loops'][0][0][0] for p in out[2:4]); assert xs_row1 == [1, 5]          # row 1 on B
    assert out[6]['loops'][0][0][0] == 3 and out[0]['loops'][0][0][1] == 9.0                    # row 3 cycles back to A


def test_circuit_row_heights(monkeypatch):
    monkeypatch.delenv('RVT_PANEL_ROWH', raising=False)
    hs = [0, 40.5, 13.5, 13.5, 15.0, 13.5, 99.0]
    assert circuit_row_heights(hs, 6, 6) == [13.5, 13.5, 15.0, 13.5, 13.5, 13.5]
    monkeypatch.setenv('RVT_PANEL_ROWH', '0'); assert circuit_row_heights(hs, 6, 3) == [13.5] * 3


def test_cell_borders_unstyled_continue_left():
    """E304 header: labels '--L-' and unstyled values -> no inner rules; body: 'LLLL' then unstyled -> full grid"""
    import types
    from rvtsheets.panelsched import cell_borders
    L, N = 2 ** 64 - 2000042, 2 ** 64 - 1
    f = types.SimpleNamespace(eid=lambda v: v - 2 ** 64 if isinstance(v, int) and v > 2 ** 63 else v)
    def c(col, tblr=None):
        st = {} if tblr is None else dict(zip(('m_borderTopLineStyle', 'm_borderBottomLineStyle', 'm_borderLeftLineStyle', 'm_borderRightLineStyle'), [L if x == 'L' else N for x in tblr]))
        return {'obj': {'m_column': col, 'm_oTableCellStyle': {'obj': st, 'ptr': 1}}, 'ptr': 1}
    b = cell_borders(f, [[c(0), c(1, '--L-'), c(2), c(3, '----')], [c(0), c(1, 'LLLL'), c(2), c(3)]])
    assert b[(0, 1)] == (False, False, True, False) and b[(0, 2)] == (False, False, False, False)
    assert b[(1, 2)] == (True, True, True, True) and b[(1, 3)] == (True, True, True, True)
    assert (0, 0) not in b
