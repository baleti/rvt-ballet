from rvtsheets import gcsched
from tests.test_gcsched import _F, _prims

FT = 304.8
SIDE_FT = 0.1640420       # 50 mm paper at 1:100 (rst_advanced S-2.x)


class _F50(_F):
    def rec(self, i):
        r = super().rec(i)
        if i == 1: r = {'fields': dict(r['fields'], m_sideWidth=SIDE_FT)}
        return r


def _frame_xs(monkeypatch, rel):
    monkeypatch.setenv('RVT_GCS_STRIPREL', rel)
    out = gcsched.rebuild({}, _F50(None), {'id': 1, 'scale': 100}, _prims())
    return sorted({round(p['pts'][0][0] * FT, 2) for p in out if p.get('part') == 'frame' and p['pts'][0][0] == p['pts'][1][0] and p.get('gcs_page') == 0})


def test_strip_double_line_relative(monkeypatch):
    # Revit: the strip double line is 0.025 x the strip (side) width apart: rst_basic S205 side 30 mm -> 0.75 mm, rst_advanced side 50 mm -> 1.25 mm
    side = round(SIDE_FT * FT * 100, 2)
    xs = _frame_xs(monkeypatch, '1')
    assert round(side - 0.025 * side, 2) in xs and side in xs and round(side - 75, 2) not in xs
    xs0 = _frame_xs(monkeypatch, '0')
    assert round(side - 75, 2) in xs0
