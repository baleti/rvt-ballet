"""85: SAVEGATE_BACKUPS=cache never creates a '.savegate' folder beside the file; backups made earlier beside the file are still listed and restorable after switching modes."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def _save(f, data):
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, data, {'modified': ['file']})


def test_cache_only_and_mode_switch(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    w = tmp_path / 'w'; w.mkdir(); f = w / 'a.bin'; f.write_bytes(b'v1')
    _save(f, b'v2'); assert (w / '.savegate').is_dir()                       # default: beside the file
    monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    _save(f, b'v3')
    assert sorted(os.listdir(w / '.savegate')) and len(B.list_backups(str(f))) == 2     # old one still found, new one in the cache
    assert all(not p.startswith(str(w / '.savegate')) for p in B.backup_dirs(str(f)))
    sg.restore(str(f)); assert f.read_bytes() == b'v2'
    w2 = tmp_path / 'w2'; w2.mkdir(); g = w2 / 'b.bin'; g.write_bytes(b'x'); _save(g, b'y')
    assert os.listdir(w2) == ['b.bin'] and len(B.list_backups(str(g))) == 1
