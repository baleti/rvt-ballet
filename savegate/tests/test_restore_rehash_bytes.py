"""restore() writes only bytes whose hash matches the backup's recorded hash: if the backup changes between the verify and the read (verify_backup passes, bytes differ), nothing is restored and the target is untouched. Fails without the re-hash of the bytes read."""
import pytest, savegate as sg
from savegate import backup as B

def test_restore_rehashes_bytes_read(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'cache'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'good' * 500); B.make_backup(str(p))
    bl = B.list_backups(str(p))
    with open(bl[0][1], 'r+b') as f: f.seek(10); f.write(b'X')      # bit rot after the verify step
    monkeypatch.setattr(B, 'verify_backup', lambda q: True)          # the first check is fooled (changed after it ran)
    p.write_bytes(b'current')
    with pytest.raises(sg.SaveError, match='changed while it was being read'):
        B.restore(str(p))
    assert p.read_bytes() == b'current'
