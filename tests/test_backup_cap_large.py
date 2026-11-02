"""backup_max_bytes with large files: the total stays near the cap, the newest backups and the OLDEST (state before the first overwrite) survive, no temp left (synthetic)."""
import os, sys, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_savegate import sg, cfg, RawAdapter, mk
from savegate import backup as B


def test_cap_keeps_oldest_and_newest(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c'))
    MB = 1 << 20; first = os.urandom(8 * MB); p = mk(tmp_path, first)
    versions = [first]
    for k in range(12):
        v = os.urandom(8 * MB); versions.append(v)
        with sg.open_doc(p, RawAdapter(), cfg(backup_keep=50, backup_max_bytes=30 * MB)) as doc:
            assert sg.save(doc, v, {'modified': ['file']}).ok
    bl = B.list_backups(p)
    datas = [open(x[1], 'rb').read() for x in bl]
    assert first in datas, 'the pre-first-overwrite backup was pruned'
    assert versions[-2] in datas, 'the newest backup (previous version) is missing'
    assert sum(x[2] for x in bl) <= 30 * MB + 16 * MB, sum(x[2] for x in bl)      # cap + the protected oldest + the newest
    assert open(p, 'rb').read() == versions[-1]
    assert not [x for x in os.listdir(str(tmp_path)) if x.endswith('.sgtmp')]
    assert not [x for x in os.listdir(str(tmp_path / '.savegate')) if x.endswith('.part')]
