"""c2x-rvtwrite 189: restore into a directory that cannot be written (no temp file possible): a clean error, the target file and the backup history intact."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
@pytest.mark.skipif(os.name == 'nt' or os.geteuid() == 0, reason='needs permission enforcement')
def test_restore_unwritable_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j')); monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    d = tmp_path / 'w'; d.mkdir(); p = str(d / 'a.dwg')
    for i in range(3): open(p, 'wb').write(b'state-%d' % i); B.make_backup(p)
    open(p, 'wb').write(b'current'); n0 = len(B.list_backups(p)); names = sorted(os.listdir(d))
    os.chmod(d, 0o555)
    try:
        with pytest.raises(Exception) as e: B.restore(p, 1)
        from savegate.errors import SaveError; assert isinstance(e.value, SaveError), repr(e.value)
    finally: os.chmod(d, 0o755)
    assert open(p, 'rb').read() == b'current' and sorted(os.listdir(d)) == names, 'target changed or temp file left'
    assert len(B.list_backups(p)) >= n0
