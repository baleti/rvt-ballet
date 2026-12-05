"""45: 30 back-to-back saves (same-second stamps) with keep=3: the just-replaced version is always the newest backup and restorable, the oldest stays, count <= keep, restore(None) returns the version before the last save."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


@pytest.mark.parametrize('keep', [2, 3, 4])
def test_rapid_chain(tmp_path, monkeypatch, keep):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v0' * 50)
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=keep)
    for i in range(1, 31):
        with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, (b'v%d' % i) * 50, {'modified': ['file']})
        bl = B.list_backups(str(f)); datas = [open(p, 'rb').read() for _, p, _ in bl]
        assert datas[0] == (b'v%d' % (i - 1)) * 50, (i, 'newest backup is not the replaced version')
        assert len(bl) <= keep and (b'v0' * 50) in datas
    B.restore(str(f))
    assert f.read_bytes() == b'v29' * 50
