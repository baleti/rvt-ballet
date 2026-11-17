"""bytes on disk differ right after the rename (fs fault): SAVE! raises DiskError and the ORIGINAL is back byte-identical; also when the backup vanished in the same window (re-stored from the held handle, then used). Synthetic."""
import os, shutil, pytest
import savegate as sg
from savegate import atomic, backup as bk
from savegate.adapters import RawAdapter
ORIG = b"orig" * 5000

def _run(tmp_path, monkeypatch, wipe):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(ORIG)
    real = atomic.commit_temp
    def ct(*a, **k):
        if wipe:
            for d in bk.backup_dirs(f):
                if os.path.isdir(d): shutil.rmtree(d)
        r = real(*a, **k)
        with open(f, "r+b") as h: h.seek(10); h.write(b"\xff\xff\xff\xff")       # damage after the rename
        return r
    monkeypatch.setattr(atomic, "commit_temp", ct)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        with pytest.raises(sg.DiskError) as ei: sg.save(d, b"new" * 7000, {"modified": ["file"]})
    assert open(f, "rb").read() == ORIG, "original not restored"
    assert [n for n in os.listdir(tmp_path) if n.endswith("sgtmp")] == []
    return str(ei.value)

def test_damage_after_rename_restores_original(tmp_path, monkeypatch):
    assert "restored from its backup" in _run(tmp_path, monkeypatch, False)

def test_damage_after_rename_and_backup_vanished(tmp_path, monkeypatch):
    assert "restored from its backup" in _run(tmp_path, monkeypatch, True)
