"""72: RESTORE with the store emptied, a truncated backup, a backup identical to the current file: clear SaveError or harmless, never a damaged target."""
import os, sys, glob, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.errors import SaveError
from savegate.adapters import RawAdapter


def _two(tmp_path, mp):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v1' * 100)
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'v2' * 100, {'modified': ['file']})
    return f


def test_no_backups(tmp_path, monkeypatch):
    f = _two(tmp_path, monkeypatch)
    for _, p, _ in B.list_backups(str(f)): os.remove(p)
    with pytest.raises(SaveError): sg.restore(str(f))
    assert f.read_bytes() == b'v2' * 100


def test_truncated_backup_refused(tmp_path, monkeypatch):
    f = _two(tmp_path, monkeypatch)
    for _, p, _ in B.list_backups(str(f)): open(p, 'r+b').truncate(50)
    with pytest.raises(SaveError): sg.restore(str(f))
    assert f.read_bytes() == b'v2' * 100 and not [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp')]


def test_bad_index_and_identical(tmp_path, monkeypatch):
    f = _two(tmp_path, monkeypatch)
    with pytest.raises(SaveError): sg.restore(str(f), 9)
    sg.restore(str(f)); assert f.read_bytes() == b'v1' * 100
    sg.restore(str(f)); assert f.read_bytes() in (b'v1' * 100, b'v2' * 100)     # newest backup is now the v2 just replaced: swaps back, never damages
