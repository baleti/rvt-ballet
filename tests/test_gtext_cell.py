from rvtsheets import gfx


class _F:
    fn = '/nonexistent.rvt'


def _c(year):
    c = gfx.Collector.__new__(gfx.Collector); c.f = _F(); c._gtext_year = year
    return c


def test_gtext_cell_by_year(monkeypatch):
    monkeypatch.delenv('RVT_GTEXT_EM', raising=False)
    monkeypatch.delenv('RVT_GTEXT_CELL', raising=False)                # default auto
    assert abs(_c(2022)._gtext_em() - 1.1172 / 0.72) < 1e-9          # PDF export era: Arial GDI cell
    assert abs(_c(2020)._gtext_em() - gfx.GTEXT_EM) < 1e-9          # image-export oracle: line box 1.15
    assert abs(_c(None)._gtext_em() - 1.1172 / 0.72) < 1e-9
    monkeypatch.setenv('RVT_GTEXT_CELL', '0')
    assert abs(_c(2022)._gtext_em() - gfx.GTEXT_EM) < 1e-9
    monkeypatch.setenv('RVT_GTEXT_CELL', '1')
    assert abs(_c(2020)._gtext_em() - 1.1172 / 0.72) < 1e-9


def test_storedw_switch(monkeypatch):
    monkeypatch.delenv('RVT_GTEXT_STOREDW', raising=False)
    assert _c(2023)._gtext_pdf('RVT_GTEXT_STOREDW') and not _c(2020)._gtext_pdf('RVT_GTEXT_STOREDW')
    monkeypatch.setenv('RVT_GTEXT_STOREDW', '0')
    assert not _c(2023)._gtext_pdf('RVT_GTEXT_STOREDW')
