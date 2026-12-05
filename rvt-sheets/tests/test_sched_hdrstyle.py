"""RVT_SCHED_HDRSTYLE: a schedule column without a body-section heading cell takes its field's heading style alignment."""
from rvtsheets.schedule import apply_header_style


def _fields():
    return [{'heading': 'Mark', 'hstyle_align': 0}, {'heading': 'Type', 'hstyle_align': 1},
            {'heading': 'Count', 'hstyle_align': 2, 'head_align': 1}, {'heading': 'X', 'hstyle_align': None}]


def test_header_style_alignment(monkeypatch):
    monkeypatch.delenv('RVT_SCHED_HDRSTYLE', raising=False)
    f = apply_header_style(_fields())
    assert f[0]['head_align'] == 0          # rme_basic stores 0: printed left
    assert f[1]['head_align'] == 1
    assert f[2]['head_align'] == 1          # a body-section heading cell wins
    assert 'head_align' not in f[3]


def test_header_style_off(monkeypatch):
    monkeypatch.setenv('RVT_SCHED_HDRSTYLE', '0')
    f = apply_header_style(_fields())
    assert 'head_align' not in f[0] and 'head_align' not in f[1]
