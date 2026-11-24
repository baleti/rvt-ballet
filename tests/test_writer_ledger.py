import os, sys, subprocess, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_writer_ledger as L

def test_chained_add_refused(tmp_path, monkeypatch):
    monkeypatch.setenv('RVT_WRITER_LEDGER', str(tmp_path / 'led'))
    monkeypatch.delenv('RVT_ADD_CHAINED_FORCE', raising=False)
    f = tmp_path / 'out.rvt'; f.write_bytes(b'abc' * 1000)
    assert L.refuse_if_chained(str(f)) is None            # unknown file: accepted
    L.record(str(f))
    assert 'REFUSED' in L.refuse_if_chained(str(f))       # a recorded writer output: refused
    g = tmp_path / 'other.rvt'; g.write_bytes(b'xyz')
    assert L.refuse_if_chained(str(g)) is None            # any other file stays accepted
    monkeypatch.setenv('RVT_ADD_CHAINED_FORCE', '1')
    assert L.refuse_if_chained(str(f)) is None            # lab override

def test_aw_auto_wired():
    s = open(os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_aw_auto.py')).read()
    assert 'refuse_if_chained(src)' in s and '_led.record(dst)' in s
