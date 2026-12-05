"""c2x-rvtwrite 202: restore when the model file was deleted (the usual 'I lost it' case): the chosen backup comes back byte-exact, no temp is left, the backup history stays."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import backup as B
def test_restore_missing_target(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = str(tmp_path / 'a.rvt')
    for i in range(3): open(p, 'wb').write(b'state-%d' % i); B.make_backup(p)
    want = open(B.list_backups(p)[0][1], 'rb').read(); n0 = len(B.list_backups(p))
    os.remove(p); B.restore(p, 0)
    assert open(p, 'rb').read() == want and len(B.list_backups(p)) == n0
    assert [x for x in os.listdir(tmp_path) if x.endswith(('.sgtmp', '.savegate-lock'))] == []
