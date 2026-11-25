import os, sys, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from rvtsheets.sheet import print_time


def test_print_time_env(monkeypatch):
    monkeypatch.setenv('RVT_SHEETS_NOW', '2026-11-22 13:18:57')
    assert print_time() == datetime.datetime(2026, 11, 22, 13, 18, 57)
    monkeypatch.setenv('RVT_SHEETS_NOW', 'bad')
    assert abs((print_time() - datetime.datetime.now()).total_seconds()) < 5
    monkeypatch.delenv('RVT_SHEETS_NOW')
    assert abs((print_time() - datetime.datetime.now()).total_seconds()) < 5


def test_pdf_time(tmp_path):
    import pymupdf
    from sheet_oracle_compare import pdf_time
    d = pymupdf.open(); d.new_page(); d.set_metadata({'creationDate': "D:20261122131857-08'00'"}); fn = str(tmp_path / 'S1.pdf'); d.save(fn)
    assert pdf_time(fn) == '2026-11-22 13:18:57'
    assert pdf_time(str(tmp_path / 'S1.png')) == ''
