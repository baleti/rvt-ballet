"""c2x-rvtwrite 188: the chosen backup vanishes (deleted by another process) between list and read during restore: a clean SaveError, the target file untouched."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
from savegate.errors import SaveError
def test_vanished_backup_refused_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = str(tmp_path / 'a.dwg')
    for i in range(3): open(p, 'wb').write(b'state-%d' % i); B.make_backup(p)
    open(p, 'wb').write(b'current')
    real = B.verify_backup
    def vanish(use):
        ok = real(use); os.remove(use); return ok      # gone right after the hash check
    monkeypatch.setattr(B, 'verify_backup', vanish)
    with pytest.raises(SaveError): B.restore(p, 1)
    assert open(p, 'rb').read() == b'current'
