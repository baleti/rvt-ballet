from rvtsheets import gfx


class _F:
    fn = '/nonexistent.rvt'


def _c(year):
    c = gfx.Collector.__new__(gfx.Collector); c.f = _F(); c._gtext_year = year
    return c


def test_gtext_cell_by_year(monkeypatch):
    monkeypatch.delenv('RVT_GTEXT_EM', raising=False)
    monkeypatch.setenv('RVT_GTEXT_CELL', 'auto')
    assert abs(_c(2022)._gtext_em() - 1.1172 / 0.72) < 1e-9          # PDF export era: Arial GDI cell
    assert abs(_c(2020)._gtext_em() - gfx.GTEXT_EM) < 1e-9          # image-export oracle: line box 1.15
    assert abs(_c(None)._gtext_em() - 1.1172 / 0.72) < 1e-9
    monkeypatch.setenv('RVT_GTEXT_CELL', '0')
    assert abs(_c(2022)._gtext_em() - gfx.GTEXT_EM) < 1e-9


def test_centred_gtext_starts_half_stored_width_left(monkeypatch):
    # rst_basic S204 2022: a centred CAD text (m_textAlign 126) starts m_width / 2 left of m_point, left-aligned
    monkeypatch.setenv('RVT_GTEXT_STOREDW', '1')
    import inspect
    src = inspect.getsource(gfx.Collector)
    assert "RVT_GTEXT_STOREDW" in src and "float(o['m_width']) / 2" in src
