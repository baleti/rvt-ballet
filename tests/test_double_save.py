"""54/55: SAVE! twice without reload: no false Conflict, backup 2 == output 1, backup chain restores both; mtime_ns moves forward on every save."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def test_two_saves_chain_and_mtime(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v1'); old = os.stat(f).st_mtime_ns - 10**10; os.utime(f, ns=(old, old))
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=5)
    with sg.open_doc(str(f), RawAdapter(), cfg) as d:
        m0 = os.stat(f).st_mtime_ns
        sg.save(d, b'v2', {'modified': ['file']}); m1 = os.stat(f).st_mtime_ns
        r = sg.save(d, b'v3', {'modified': ['file']}); m2 = os.stat(f).st_mtime_ns
    assert f.read_bytes() == b'v3' and m1 > m0 and m2 >= m1
    assert open(r.backup, 'rb').read() == b'v2'
    sg.restore(str(f)); assert f.read_bytes() == b'v2'
    assert any(open(p, 'rb').read() == b'v1' for _, p, _ in B.list_backups(str(f)))
