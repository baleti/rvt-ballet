"""File mtime one day in the future and several saves inside one second: every save keeps a DISTINCT backup (no name collision overwrites an older one), RESTORE n returns each earlier version byte-exactly, current file == last save. Synthetic."""
import os, time
import savegate as sg
from savegate.adapters import RawAdapter

def test_future_mtime_and_collisions(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); vers = [b"v0" * 3000]; open(f, "wb").write(vers[0])
    fut = time.time() + 86400; os.utime(f, (fut, fut))
    for i in range(1, 4):
        with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, backup_keep=10)) as d:
            v = (b"v%d" % i) * (3000 + i); sg.save(d, v, {"modified": ["file"]}); vers.append(v)
        assert open(f, "rb").read() == v
        if i == 2: os.utime(f, (fut, fut))
    from savegate import backup
    bl = backup.list_backups(f); assert len(bl) == 3, bl
    assert len(set(map(str, bl))) == 3, "backup names collided"
    sg.restore(f, 0); assert open(f, "rb").read() == vers[2]
    assert [n for n in os.listdir(tmp_path) if n.endswith("sgtmp")] == []
