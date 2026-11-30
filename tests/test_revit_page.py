"""PDF page = Revit 2022+ export page: sheet size floored to 1/600 in, sheet centred; 42 in wide sheets print 25202 units (EMPIRICAL);
only pages larger than the sheet are applied, by widening the MediaBox symmetrically after printing (content untouched)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from rvtsheets.pdf import revit_page, exact_page

ARCH_E1 = '<svg xmlns="http://www.w3.org/2000/svg" width="1066.80mm" height="762.00mm" viewBox="0 0 1066.800 762.000"></svg>'
A1 = '<svg xmlns="http://www.w3.org/2000/svg" width="840.00mm" height="594.00mm" viewBox="0 0 840.000 594.000"></svg>'


def test_42in_sheet_page_3024_24(monkeypatch):
    monkeypatch.delenv('RVT_REVIT_PAGE', raising=False)
    w, h = revit_page(ARCH_E1)
    assert w == pytest.approx(3024.24, abs=0.005) and h == pytest.approx(2160.0, abs=0.005)     # Snowdon MediaBox [-1512.12 -1080 1512.12 1080]


def test_a1_page_not_shrunk(monkeypatch):
    monkeypatch.delenv('RVT_REVIT_PAGE', raising=False)
    assert revit_page(A1) is None


def test_off_switch(monkeypatch):
    monkeypatch.setenv('RVT_REVIT_PAGE', '0')
    assert revit_page(ARCH_E1) is None


def test_exact_page_widens_symmetrically_content_untouched(tmp_path):
    pymupdf = pytest.importorskip('pymupdf')
    d = pymupdf.open(); p = d.new_page(width=3024, height=2160); p.draw_line((0, 10), (3024, 10)); f = str(tmp_path / 'a.pdf'); d.save(f)
    exact_page(f, (3024.24, 2160.0))
    q = pymupdf.open(f)[0]
    assert q.rect.width == pytest.approx(3024.24, abs=0.01) and q.rect.height == pytest.approx(2160, abs=0.01)
    r = q.get_drawings()[0]['rect']
    assert r.x0 == pytest.approx(0.12, abs=0.01) and r.x1 == pytest.approx(3024.12, abs=0.01)      # sheet 0.12 pt in from each side, as Revit
