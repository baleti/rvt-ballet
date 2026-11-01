"""No backup store is writable: SAVE! refuses with DiskError BEFORE replacing; original identical, no temp left (synthetic, POSIX non-root)."""
import os, sys, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter

pytestmark = pytest.mark.skipif(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), reason='POSIX non-root')


def test_no_backup_store(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    ro = tmp_path / 'ro'; ro.mkdir(); os.chmod(ro, stat.S_IRUSR | stat.S_IXUSR)
    monkeypatch.setattr(B, 'backup_dirs', lambda p: [str(ro / 'a'), str(ro / 'b')])
    work = tmp_path / 'w'; work.mkdir(); f = work / 'a.bin'; f.write_bytes(b'original')
    try:
        with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
            with pytest.raises(B.DiskError): sg.save(doc, b'new content', {'modified': ['file']})
    finally: os.chmod(ro, 0o700)
    assert f.read_bytes() == b'original'
    assert sorted(os.listdir(work)) == ['a.bin'], os.listdir(work)
