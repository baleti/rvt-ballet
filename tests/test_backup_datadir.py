"""cache-mode backups live in a DATA dir (not purgeable cache); backups an older version put in the cache dir are still listed (synthetic)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, cfg, RawAdapter, mk
from savegate import backup as B


def test_new_backups_in_data_dir_old_ones_still_listed(tmp_path, monkeypatch):
    monkeypatch.delenv('SAVEGATE_CACHE', raising=False); monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'cache')); monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data')); monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    proj = tmp_path / 'proj'; proj.mkdir(); p = mk(proj, b'original')
    old = B._read_dirs(p)[-1]; assert old.startswith(str(tmp_path / 'cache')), old
    os.makedirs(old); open(os.path.join(old, 'a.bin.20200101-000000-000-%08x' % 1), 'wb').write(b'legacy')       # not hash-valid: only listing is checked
    with sg.open_doc(p, RawAdapter(), cfg()) as doc: assert sg.save(doc, b'NEW', {'modified': ['file']}).ok
    names = [x[1] for x in B.list_backups(p)]
    assert any(n.startswith(str(tmp_path / 'data')) for n in names), names
    assert any(n.startswith(str(tmp_path / 'cache')) for n in names), names
    assert not os.path.exists(str(proj / '.savegate'))
