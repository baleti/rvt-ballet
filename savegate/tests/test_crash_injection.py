"""63: an interrupt (KeyboardInterrupt/SystemExit/MemoryError) at each step of SAVE!: the file is exactly the old or exactly the new bytes, no temp stays, the lock is released so the next save works."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core, atomic, backup
from savegate.adapters import RawAdapter

STEPS = [(core, '_produce'), (core, 'check_unchanged'), (core, 'make_backup'), (atomic, 'commit_temp'), (core, '_finish_check'), (atomic, 'full_fsync'), (atomic, 'fsync_dir')]


@pytest.mark.parametrize('exc', [KeyboardInterrupt, SystemExit, MemoryError, OSError])
@pytest.mark.parametrize('mod,name', STEPS)
def test_interrupt_at_step(tmp_path, monkeypatch, mod, name, exc):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    cfg = sg.Config(allow_overwrite=True, require_gate=False)
    real = getattr(mod, name); n = {'c': 0}
    def boom(*a, **k):
        n['c'] += 1
        if n['c'] == 1 or name == 'check_unchanged' and n['c'] == 2: raise exc()
        return real(*a, **k)
    d = sg.open_doc(str(f), RawAdapter(), cfg)
    monkeypatch.setattr(mod, name, boom)
    try:
        with pytest.raises((exc, sg.SaveError)): sg.save(d, b'new bytes', {'modified': ['file']})
    finally: monkeypatch.undo()
    assert f.read_bytes() in (b'orig', b'new bytes')
    assert [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp') or x.endswith('.savegate-lock')] == []
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    cur = f.read_bytes()
    d2 = sg.open_doc(str(f), RawAdapter(), cfg); sg.save(d2, b'again', {'modified': ['file']}); assert f.read_bytes() == b'again'
    assert any(open(p, 'rb').read() == cur for _, p, _ in sg.list_backups(str(f)))
