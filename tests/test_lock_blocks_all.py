"""While one process holds the document's lock (a save or a restore in progress) a second SAVE or RESTORE is refused as Locked: no backup made, no temp left, bytes untouched (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, cfg, RawAdapter, mk
from savegate import backup as B
from savegate.guard import Lock


def test_save_and_restore_refused_while_locked(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c'))
    p = mk(tmp_path, b'original')
    with sg.open_doc(p, RawAdapter(), cfg()) as doc: assert sg.save(doc, b'v2', {'modified': ['file']}).ok
    before = sorted(os.listdir(str(tmp_path))); nb = len(B.list_backups(p)); cur = open(p, 'rb').read()
    with Lock(p):
        with sg.open_doc(p, RawAdapter(), cfg()) as doc2:
            with pytest.raises(sg.Locked): sg.save(doc2, b'v3', {'modified': ['file']})
        with pytest.raises(sg.Locked): sg.restore(p)
    assert open(p, 'rb').read() == cur and len(B.list_backups(p)) == nb
    assert sorted(x for x in os.listdir(str(tmp_path)) if not x.endswith('lock')) == [x for x in before if not x.endswith('lock')]
    sg.restore(p); assert open(p, 'rb').read() == b'original'       # lock released: works again
