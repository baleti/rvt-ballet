"""41: not enough free space (simulated, e.g. a >2 GB file on a small volume): DiskError before any temp/backup is written; original identical."""
import os, sys, collections, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import space
from savegate.errors import DiskError
from savegate.adapters import RawAdapter
U = collections.namedtuple('U', 'total used free')


def _doc(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    return f, sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))


def test_target_volume_full(tmp_path, monkeypatch):
    f, d = _doc(tmp_path, monkeypatch)
    monkeypatch.setattr(space.shutil, 'disk_usage', lambda p: U(10, 10, 100))
    with d, pytest.raises(DiskError, match='free space'): sg.save(d, b'n' * 5000, {'modified': ['file']})
    assert f.read_bytes() == b'orig' and [x for x in os.listdir(tmp_path) if x != 'j'] == ['a.bin'] and not os.path.exists(tmp_path / 'c')


def test_backup_volumes_full(tmp_path, monkeypatch):
    f, d = _doc(tmp_path, monkeypatch)
    monkeypatch.setattr(space, '_free', lambda p: 10 if 'savegate' in p or os.sep + 'c' in p else 10**12 if p == str(tmp_path) else 10)
    with d, pytest.raises(DiskError): sg.save(d, b'new', {'modified': ['file']})
    assert f.read_bytes() == b'orig'


def test_enough_space_and_unknown_do_not_block(tmp_path, monkeypatch):
    f, d = _doc(tmp_path, monkeypatch)
    with d: sg.save(d, b'new', {'modified': ['file']})
    assert f.read_bytes() == b'new'
    monkeypatch.setattr(space.shutil, 'disk_usage', lambda p: (_ for _ in ()).throw(OSError('x')))
    f2, d2 = _doc(tmp_path, monkeypatch)
    with d2: sg.save(d2, b'new2', {'modified': ['file']})
    assert f2.read_bytes() == b'new2'
