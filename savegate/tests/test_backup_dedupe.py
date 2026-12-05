"""repeated no-op saves reuse the newest backup instead of flooding the history with identical copies; distinct versions are all kept; a corrupted newest backup is not reused."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def _env(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))


def _save(f, data):
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)) as d: sg.save(d, data, {'modified': ['file']})


def test_noop_saves_do_not_duplicate(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch); f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    _save(f, b'v1')
    for _ in range(30): _save(f, b'v1')
    got = [open(p, 'rb').read() for _, p, _ in B.list_backups(str(f))]
    assert got == [b'v0', b'v1'][::-1] or sorted(got) == [b'v0', b'v1'], got      # v0 once, v1 (the pre-save content of the no-op saves) once


def test_distinct_versions_all_kept(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch); f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    for i in range(1, 6): _save(f, b'v%d' % i)
    assert [open(p, 'rb').read() for _, p, _ in B.list_backups(str(f))] == [b'v4', b'v3', b'v2', b'v1', b'v0']


def test_damaged_newest_backup_not_reused(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch); f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    _save(f, b'v1'); _save(f, b'v1')
    p = B.list_backups(str(f))[0][1]; open(p, 'wb').write(b'XX')
    _save(f, b'v1')
    assert any(open(q, 'rb').read() == b'v1' for _, q, _ in B.list_backups(str(f)))
