"""104: backup order comes from a per-file monotonic stamp, not file mtimes or the wall clock: touched mtimes, a clock set back and a repeated DST hour never make RESTORE pick an older version."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def _env(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))


def _save(f, data):
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)) as d: sg.save(d, data, {'modified': ['file']})


def test_touched_mtimes_do_not_reorder(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch); f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    for i in range(1, 5): _save(f, b'v%d' % i)
    bl = B.list_backups(str(f)); assert [open(p, 'rb').read() for _, p, _ in bl] == [b'v3', b'v2', b'v1', b'v0']
    for k, (_, p, _) in enumerate(bl): os.utime(p, ns=(10**9 * (k + 1), 10**9 * (k + 1)))      # a sync client rewrote every mtime, oldest looks newest
    assert [open(p, 'rb').read() for _, p, _ in B.list_backups(str(f))] == [b'v3', b'v2', b'v1', b'v0']
    sg.restore(str(f)); assert f.read_bytes() == b'v3'


def test_clock_set_back_still_newest_first(tmp_path, monkeypatch):
    import types, datetime
    _env(tmp_path, monkeypatch); f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    _save(f, b'v1'); _save(f, b'v2')
    real_time = time.time
    back = types.SimpleNamespace(time=lambda: real_time() - 3600, sleep=time.sleep,
                                 strftime=lambda fmt, *a: datetime.datetime.fromtimestamp(real_time() - 3600).strftime(fmt))
    monkeypatch.setattr(B, 'time', back)                              # DST fall-back / clock correction: an hour earlier than the existing backups
    _save(f, b'v3'); _save(f, b'v4')
    assert [open(p, 'rb').read() for _, p, _ in B.list_backups(str(f))] == [b'v3', b'v2', b'v1', b'v0']
    sg.restore(str(f)); assert f.read_bytes() == b'v3'
