"""c2x-rvtwrite 186: restore() backs up the current file first; that backup can push the history over `keep` and prune the very backup being restored. The restore must still bring back exactly that backup."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
def test_restore_every_backup_at_keep_limit(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    for which in range(20):
        d = tmp_path / ('d%d' % which); d.mkdir(); p = str(d / 'a.dwg')
        for i in range(20):
            open(p, 'wb').write(b'state-%d' % i); B.make_backup(p)
        open(p, 'wb').write(b'current-unsaved')
        bl = B.list_backups(p); assert len(bl) == 20
        want = open(bl[which][1], 'rb').read()
        B.restore(p, which)
        assert open(p, 'rb').read() == want, which
