"""64: pruning never removes the only backup of the version just replaced; the oldest (pre-first-overwrite) stays with keep>=2; tiny max_bytes keeps the newest."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


@pytest.mark.parametrize('keep,maxb', [(1, 0), (2, 0), (3, 0), (5, 1), (2, 1), (1, 1)])
def test_prune(tmp_path, monkeypatch, keep, maxb):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v0' * 50)
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=keep, backup_max_bytes=maxb)
    for i in range(1, 6):
        with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, (b'v%d' % i) * 50, {'modified': ['file']})
        datas = [open(p, 'rb').read() for _, p, _ in B.list_backups(str(f))]
        assert (b'v%d' % (i - 1)) * 50 in datas, (i, len(datas))       # the version just replaced is always restorable
        assert 1 <= len(datas) <= max(keep, 1)
    if keep >= 2 and not maxb: assert (b'v0' * 50) in datas
