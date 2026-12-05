"""c2x-rvtwrite 196: an interrupt at each step of restore(): the file is exactly the current or exactly the restored bytes (never mixed), no temp or lock stays, and a second restore works."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B, atomic
STEPS = [(B, 'make_backup'), (B, 'write_temp'), (B, 'commit_temp'), (atomic, 'full_fsync'), (atomic, 'fsync_dir')]
@pytest.mark.parametrize('exc', [KeyboardInterrupt, SystemExit, MemoryError, OSError])
@pytest.mark.parametrize('mod,name', STEPS)
def test_restore_interrupt(tmp_path, monkeypatch, mod, name, exc):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = str(tmp_path / 'a.bin')
    for i in range(3): open(p, 'wb').write(b'state-%d' % i * 1000); B.make_backup(p)
    open(p, 'wb').write(b'current' * 1000); want = open(B.list_backups(p)[1][1], 'rb').read(); cur = b'current' * 1000
    real = getattr(mod, name); n = {'c': 0}
    def boom(*a, **k):
        n['c'] += 1
        if n['c'] == 1: raise exc()
        return real(*a, **k)
    monkeypatch.setattr(mod, name, boom)
    try:
        try: B.restore(p, 1)
        except BaseException: pass      # a failed fsync after the rename may be tolerated (file already replaced); the invariants below are what matter
    finally: monkeypatch.undo()
    assert open(p, 'rb').read() in (cur, want), 'mixed file after interrupt at %s' % name
    assert [x for x in os.listdir(tmp_path) if x.endswith(('.sgtmp', '.savegate-lock'))] == []
    bl = B.list_backups(p); i = next(k for k, b in enumerate(bl) if open(b[1], 'rb').read() == want)      # the chosen backup survived
    B.restore(p, i); assert open(p, 'rb').read() == want
