"""c2x-rvtwrite 199: restore through a symlinked model path replaces the REAL file and keeps the link (a plain rename over the link would replace the link by a regular file)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
@pytest.mark.skipif(os.name == 'nt', reason='symlinks')
def test_restore_via_symlink(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    real = tmp_path / 'real.rvt'; link = tmp_path / 'link.rvt'; os.symlink(real, link)
    rp = str(real)
    for i in range(3): real.write_bytes(b'state-%d' % i); B.make_backup(rp)
    real.write_bytes(b'current')
    want = open(B.list_backups(rp)[1][1], 'rb').read()
    sg.restore(str(link), 1)
    assert os.path.islink(link), 'the symlink was replaced by a regular file'
    assert real.read_bytes() == want
