"""the backup disappears (cleaner, sync client, rm) between its verification and the rename: (a) before the last pre-commit check -> refused, original untouched; (b) inside commit_temp -> save done, the backup is stored again from the held handle. Synthetic data."""
import os, shutil, pytest
import savegate as sg
from savegate import atomic, backup as bk
from savegate.adapters import RawAdapter

def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(b"orig" * 5000); return f

def _wipe(f):
    for d in bk.backup_dirs(f):
        if os.path.isdir(d): shutil.rmtree(d)

def test_backup_gone_before_precommit_check_refuses(tmp_path, monkeypatch):
    f = _setup(tmp_path, monkeypatch)
    real = sg.core.make_backup
    def mb(*a, **k):
        r = real(*a, **k); os.remove(r); return r
    monkeypatch.setattr(sg.core, "make_backup", mb)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        with pytest.raises(sg.DiskError): sg.save(d, b"new", {"modified": ["file"]})
    assert open(f, "rb").read() == b"orig" * 5000
    assert [n for n in os.listdir(tmp_path) if n.startswith(".") or n.endswith("tmp")] == []

def test_backup_gone_inside_commit_is_recreated(tmp_path, monkeypatch):
    f = _setup(tmp_path, monkeypatch)
    real = atomic.commit_temp
    def ct(*a, **k):
        _wipe(f); return real(*a, **k)
    monkeypatch.setattr(atomic, "commit_temp", ct)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        r = sg.save(d, b"new", {"modified": ["file"]})
    assert open(f, "rb").read() == b"new"
    bs = sg.list_backups(f); assert bs and open(bs[0][1], "rb").read() == b"orig" * 5000
    assert any("disappeared" in w for w in r.report.get("warnings", []))

def test_backup_gone_inside_commit_no_held_handle(tmp_path, monkeypatch):
    """Windows-like: the pre-commit handle cannot be opened, loaded bytes are the fallback"""
    f = _setup(tmp_path, monkeypatch)
    real = atomic.commit_temp
    def ct(*a, **k):
        _wipe(f); return real(*a, **k)
    monkeypatch.setattr(atomic, "commit_temp", ct)
    import builtins; ro = builtins.open
    def fo(p, mode="r", *a, **k):
        if mode == "rb" and os.path.realpath(str(p)) == os.path.realpath(f) and getattr(fo, "armed", False): raise OSError("simulated share lock")
        return ro(p, mode, *a, **k)
    monkeypatch.setattr(sg.core, "open", fo, raising=False)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        fo.armed = True
        r = sg.save(d, b"new", {"modified": ["file"]})
    assert open(f, "rb").read() == b"new"
    bs = sg.list_backups(f); assert bs and open(bs[0][1], "rb").read() == b"orig" * 5000
    assert any("disappeared" in w for w in r.report.get("warnings", []))
