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
    assert 'refuse_if_chained(src)' in s and '_led.record(dst, src)' in s

def test_chain2_opt_in_sets_skips(tmp_path, monkeypatch):
    monkeypatch.setenv('RVT_WRITER_LEDGER', str(tmp_path / 'led'))
    for k in ('RVT_ADD_CHAINED_FORCE', 'RVT_ADD_CHAIN2', 'HDR_SKIP', 'REC_SKIP'): monkeypatch.delenv(k, raising=False)
    a = tmp_path / 'a.rvt'; a.write_bytes(b'a' * 100); b = tmp_path / 'b.rvt'; b.write_bytes(b'b' * 100); c = tmp_path / 'c.rvt'; c.write_bytes(b'c' * 100)
    L.record(str(a)); L.record(str(b), str(a)); L.record(str(c), str(b))
    assert L.depth(str(a)) == 1 and L.depth(str(b)) == 2 and L.depth(str(c)) == 3
    assert 'REFUSED' in L.refuse_if_chained(str(a))                  # default: still refused
    monkeypatch.setenv('RVT_ADD_CHAIN2', '1')
    assert L.refuse_if_chained(str(a)) is None and os.environ['HDR_SKIP'] == '1' and os.environ['REC_SKIP'] == '1'
    monkeypatch.delenv('HDR_SKIP'); monkeypatch.delenv('REC_SKIP')
    assert L.refuse_if_chained(str(b)) is None and os.environ['HDR_SKIP'] == '2' and os.environ['REC_SKIP'] == '2'   # third add VM-verified (381)
    monkeypatch.delenv('HDR_SKIP'); monkeypatch.delenv('REC_SKIP')
    assert 'REFUSED' in L.refuse_if_chained(str(c))                  # depth 3 (fourth add) unverified: refused

def test_lead_rule():
    assert L._lead([10, 11, 3, 5, 2]) == 2          # two new ids in front, all above the rest
    assert L._lead([3, 5, 2, 4]) == 0               # nothing above everything after it
    assert L._lead([11, 12, 13, 3, 5]) == 3
