"""an outside program changes the file right after the backup was made (before the final re-stat): the save must refuse (Conflict) and leave THEIR version in place, never overwrite it. Synthetic. (A change inside the last microseconds between the held-handle open and the rename cannot be detected on POSIX without cooperative locking: documented residual race.)"""
import os, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def test_external_change_after_backup_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); orig = b"orig" * 5000; open(f, "wb").write(orig); ext = orig[:50] + b"EXTERNAL" + orig[58:]
    real = sg.core.make_backup
    def mb(*a, **k):
        r = real(*a, **k)
        os.rename(f, f + ".x"); open(f, "wb").write(ext); os.remove(f + ".x")     # new inode, other bytes, same size
        return r
    monkeypatch.setattr(sg.core, "make_backup", mb)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        with pytest.raises(Exception) as ei: sg.save(d, b"new" * 7000, {"modified": ["file"]})
    assert open(f, "rb").read() == ext, "their version was overwritten"
    assert "changed on disk" in str(ei.value) or "nothing was replaced" in str(ei.value), str(ei.value)
    assert [n for n in os.listdir(tmp_path) if n.endswith("sgtmp")] == []
