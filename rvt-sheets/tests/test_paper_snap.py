"""PDF page = sheet size like Revit's PDF export (pdf.snap_paper off by default)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.pdf import snap_paper

SVG = '<svg width="1188.00mm" height="840.00mm" viewBox="0 0 1188.000 840.000"></svg>'      # 2022 rme_basic M701 title block


def test_default_keeps_sheet_size(monkeypatch):
    monkeypatch.delenv('RVT_PAPER_SNAP', raising=False)
    assert snap_paper(SVG) == SVG


def test_opt_in_snaps_to_a0(monkeypatch):
    monkeypatch.setenv('RVT_PAPER_SNAP', '1')
    assert 'width="1189.00mm"' in snap_paper(SVG)
