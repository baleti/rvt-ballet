"""c2x-rvtwrite 192: 60 alternating restores (each adds a safety backup and prunes) never lose the oldest backup (the state before the first overwrite) and every restore returns exactly the chosen content."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
def test_repeated_restores(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = str(tmp_path / 'a.dwg'); open(p, 'wb').write(b'ORIGINAL'); B.make_backup(p)
    for i in range(1, 6): open(p, 'wb').write(b'save-%d' % i); B.make_backup(p)
    open(p, 'wb').write(b'save-6')
    for k in range(60):
        bl = B.list_backups(p); which = (k * 7) % len(bl)
        want = open(bl[which][1], 'rb').read(); B.restore(p, which)
        assert open(p, 'rb').read() == want, (k, which)
        assert open(B.list_backups(p)[-1][1], 'rb').read() == b'ORIGINAL', 'oldest backup lost at restore %d' % k
