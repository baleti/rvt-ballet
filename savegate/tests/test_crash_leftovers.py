"""47: a crash during a backup write leaves '.part'; restore/list ignore it, the next save sweeps stale ones (not fresh ones).
46: unwritable journal dir must not break or corrupt a save (falls back to temp); a failing journal write is swallowed. Synthetic."""
import os, sys, time, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def _env(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))


def test_stale_part_swept_fresh_kept_restore_ignores(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    f = tmp_path / 'a.bin'; f.write_bytes(b'v1')
    cfg = sg.Config(allow_overwrite=True, require_gate=False)
    with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, b'v2', {'modified': ['file']})
    bd = B.backup_dirs(str(f))[0]
    stale = os.path.join(bd, 'a.bin.20200101-000000-000-deadbeef.part'); fresh = os.path.join(bd, 'a.bin.20990101-000000-000-cafebabe.part')
    other = os.path.join(bd, 'b.bin.20200101-000000-000-deadbeef.part')
    for p in (stale, fresh, other): open(p, 'wb').write(b'torn')
    old = time.time() - 7200; os.utime(stale, (old, old)); os.utime(other, (old, old))
    assert all('.part' not in n for n, _, _ in B.list_backups(str(f)))
    with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, b'v3', {'modified': ['file']})
    assert not os.path.exists(stale) and os.path.exists(fresh) and os.path.exists(other)
    assert f.read_bytes() == b'v3'
    B.restore(str(f)); assert f.read_bytes() == b'v2'


@pytest.mark.skipif(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), reason='POSIX non-root')
def test_journal_dir_unwritable_save_still_exact(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    ro = tmp_path / 'ro'; ro.mkdir(); os.chmod(ro, stat.S_IRUSR | stat.S_IXUSR)
    monkeypatch.setenv('SAVEGATE_JOURNAL', str(ro / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    try:
        with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
            sg.save(d, b'new', {'modified': ['file']})
    finally: os.chmod(ro, 0o700)
    assert f.read_bytes() == b'new' and len(B.list_backups(str(f))) == 1


def test_journal_write_enospc_swallowed(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    import savegate.journal as J
    def boom(fd): raise OSError(28, 'No space left on device')
    monkeypatch.setattr(J, 'full_fsync', boom)
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        sg.save(d, b'new', {'modified': ['file']})
    assert f.read_bytes() == b'new'
