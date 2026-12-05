"""backup_keep=2, the fresh backup vanishes inside every commit: after each save the store still holds the version that was just replaced (re-stored), and never more than keep+1 files. Synthetic."""
import os, shutil
import savegate as sg
from savegate import atomic, backup as bk
from savegate.adapters import RawAdapter

def test_retention_with_vanishing_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); versions = [bytes([65 + i]) * 4000 for i in range(5)]; open(f, "wb").write(versions[0])
    real = atomic.commit_temp
    def ct(*a, **k):
        for d in bk.backup_dirs(f):
            if os.path.isdir(d): shutil.rmtree(d)
        return real(*a, **k)
    monkeypatch.setattr(atomic, "commit_temp", ct)
    for i in range(1, 5):
        with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, backup_keep=2)) as d:
            sg.save(d, versions[i], {"modified": ["file"]})
        assert open(f, "rb").read() == versions[i]
        bs = sg.list_backups(f); assert 1 <= len(bs) <= 3, len(bs)
        assert open(bs[0][1], "rb").read() == versions[i - 1], "newest backup is not the replaced version at step %d" % i
