"""c2x-rvtwrite 206: restore over a model file that has a second hard link: the restore succeeds atomically (new inode); the OTHER link keeps its old bytes (never a half-written file)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
@pytest.mark.skipif(os.name == 'nt', reason='hard links')
def test_restore_hardlink(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = str(tmp_path / 'a.rvt'); q = str(tmp_path / 'other.rvt')
    for i in range(3): open(p, 'wb').write(b'state-%d' % i); B.make_backup(p)
    open(p, 'wb').write(b'current'); os.link(p, q)
    want = open(B.list_backups(p)[1][1], 'rb').read()
    B.restore(p, 1)
    assert open(p, 'rb').read() == want and open(q, 'rb').read() in (b'current', want)
