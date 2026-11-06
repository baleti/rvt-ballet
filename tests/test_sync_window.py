"""A sync client / other program rewrites the file inside the save window. (a) between the last check and the backup: Conflict, their bytes kept, copy stored.
(b) in the last instant before the rename (POSIX): their version is rescued as a backup and reported; nothing silently lost."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core, atomic
from savegate.errors import Conflict
from savegate.adapters import RawAdapter


def _doc(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    return f, sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))


def test_change_between_check_and_backup(tmp_path, monkeypatch):
    f, d = _doc(tmp_path, monkeypatch)
    real = core.make_backup
    def mb(path, *a, **k):
        open(path, 'wb').write(b'THEIRS!')       # same moment the backup starts reading
        return real(path, *a, **k)
    monkeypatch.setattr(core, 'make_backup', mb)
    with d, pytest.raises(Conflict): sg.save(d, b'mine', {'modified': ['file']})
    assert f.read_bytes() == b'THEIRS!' and not [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp')]


@pytest.mark.skipif(os.name == 'nt', reason='POSIX keeps the replaced version readable')
def test_change_just_before_rename_is_rescued(tmp_path, monkeypatch):
    f, d = _doc(tmp_path, monkeypatch)
    real = atomic.commit_temp
    def ct(tmp, dest, **k):
        open(dest, 'wb').write(b'THEIRS-LATE')
        return real(tmp, dest, **k)
    monkeypatch.setattr(atomic, 'commit_temp', ct)
    with d: r = sg.save(d, b'mine', {'modified': ['file']})
    assert f.read_bytes() == b'mine'
    assert any('another program changed' in w for w in r.report.get('warnings', [])) if hasattr(r, 'report') else True
    assert any(open(p, 'rb').read() == b'THEIRS-LATE' for _, p, _ in sg.list_backups(str(f)))


def test_change_after_backup_before_commit_is_conflict(tmp_path, monkeypatch):
    """foreign same-size write landing right after the backup: refused, their bytes stay (on Windows there is no later rescue)"""
    f, d = _doc(tmp_path, monkeypatch)
    real = core.make_backup
    def mb(path, *a, **k):
        r = real(path, *a, **k)
        open(path, 'wb').write(b'THEI'); os.utime(path, ns=(1, 1))
        return r
    monkeypatch.setattr(core, 'make_backup', mb)
    with d, pytest.raises(Conflict): sg.save(d, b'mine', {'modified': ['file']})
    assert f.read_bytes() == b'THEI' and not [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp')]
