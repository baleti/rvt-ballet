"""PDF page = Revit 2022+ export page: sheet size floored to 1/600 in, sheet centred; 42 in wide sheets print 25202 units (EMPIRICAL)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from rvtsheets.pdf import revit_page, exact_page

ARCH_E1 = '<svg xmlns="http://www.w3.org/2000/svg" width="1066.80mm" height="762.00mm" viewBox="0 0 1066.800 762.000"><rect x="0" y="0" width="1066.8" height="762"/></svg>'
A1 = '<svg xmlns="http://www.w3.org/2000/svg" width="840.00mm" height="594.00mm" viewBox="0 0 840.000 594.000"></svg>'


def _size(svg):
    import re
    m = re.match(r'<svg [^>]*?width="([\d.]+)mm" height="([\d.]+)mm" viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg)
    return [float(v) for v in m.groups()]


def test_42in_sheet_prints_3024_24pt_centred(monkeypatch):
    monkeypatch.delenv('RVT_REVIT_PAGE', raising=False)
    w, h, vx, vy, vw, vh = _size(revit_page(ARCH_E1))
    assert w * 72 / 25.4 == pytest.approx(3024.24, abs=0.005)           # Snowdon MediaBox [-1512.12 -1080 1512.12 1080]
    assert h * 72 / 25.4 == pytest.approx(2160.0, abs=0.005)
    assert -vx * 72 / 25.4 == pytest.approx(0.12, abs=0.005) and vy == 0  # title block 0.12 pt in from the left edge


def test_a1_floors_to_device_units(monkeypatch):
    monkeypatch.delenv('RVT_REVIT_PAGE', raising=False)
    w, h, vx, vy, vw, vh = _size(revit_page(A1))
    assert w * 72 / 25.4 == pytest.approx(2381.04, abs=0.005)           # rst_basic MediaBox [-1190.52 -841.86 1190.52 841.86]
    assert h * 72 / 25.4 == pytest.approx(1683.72, abs=0.005)


def test_off_switch(monkeypatch):
    monkeypatch.setenv('RVT_REVIT_PAGE', '0')
    assert revit_page(ARCH_E1) == ARCH_E1


def test_exact_page_sets_fractional_mediabox(tmp_path, monkeypatch):
    pymupdf = pytest.importorskip('pymupdf')
    monkeypatch.delenv('RVT_REVIT_PAGE', raising=False)
    svg = revit_page(ARCH_E1)
    d = pymupdf.open(); p = d.new_page(width=3024, height=2160); p.draw_line((0.12, 10), (3024.12, 10)); f = str(tmp_path / 'a.pdf'); d.save(f)
    exact_page(f, svg)
    q = pymupdf.open(f)[0]
    assert q.rect.width == pytest.approx(3024.24, abs=0.01) and q.rect.height == pytest.approx(2160, abs=0.01)
    assert q.get_drawings()[0]['rect'].x1 == pytest.approx(3024.12, abs=0.01)     # content kept in place
