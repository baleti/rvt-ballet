"""restore() refuses a backup that is truncated, extended, or swapped for other bytes under the original's name; the document stays untouched (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, cfg, RawAdapter, mk
from savegate import backup as B


@pytest.mark.parametrize('how', ['truncate', 'extend', 'swap', 'empty'])
def test_tampered_backup_not_restored(tmp_path, monkeypatch, how):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c'))
    p = mk(tmp_path, b'original' * 100)
    with sg.open_doc(p, RawAdapter(), cfg()) as doc: assert sg.save(doc, b'NEW' * 50, {'modified': ['file']}).ok
    bp = B.list_backups(p)[0][1]; good = open(bp, 'rb').read(); cur = open(p, 'rb').read()
    open(bp, 'wb').write({'truncate': good[:-1], 'extend': good + b'\0', 'swap': b'someone else' * 70, 'empty': b''}[how])
    with pytest.raises(Exception): B.restore(p)
    assert open(p, 'rb').read() == cur
    assert not [x for x in os.listdir(str(tmp_path)) if x.endswith(('.sgtmp', '.part', '.restore-tmp'))]
    open(bp, 'wb').write(good); B.restore(p); assert open(p, 'rb').read() == good
