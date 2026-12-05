"""SAVEGATE_CACHE / SAVEGATE_JOURNAL given as relative or ~ paths must mean ONE place for the life of the process (not 'wherever the cwd is now'): backups made before a chdir
must still be listed and restorable after it, and '~' must expand. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

def test_chdir_between_save_and_list(tmp_path, monkeypatch):
    a = tmp_path / 'a'; a.mkdir(); b = tmp_path / 'b'; b.mkdir()
    monkeypatch.chdir(a); monkeypatch.setenv('SAVEGATE_CACHE', 'rel-cache'); monkeypatch.setenv('SAVEGATE_JOURNAL', 'rel-j'); monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    f = tmp_path / 'f.bin'; f.write_bytes(b'orig')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'new', {'modified': ['file']})
    assert sg.list_backups(str(f))
    monkeypatch.chdir(b)
    assert sg.list_backups(str(f)), 'backups vanished after chdir (relative SAVEGATE_CACHE resolved against the new cwd)'

def test_tilde_expands(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path)); monkeypatch.setenv('USERPROFILE', str(tmp_path)); monkeypatch.setenv('SAVEGATE_CACHE', '~/sgc'); monkeypatch.setenv('SAVEGATE_JOURNAL', '~/sgj')
    monkeypatch.chdir(tmp_path)
    f = tmp_path / 'f.bin'; f.write_bytes(b'orig')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'new', {'modified': ['file']})
    assert not os.path.exists(tmp_path / '~'), 'a literal ~ directory was created'
