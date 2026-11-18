"""SAVE! of a.rvt must not delete, rename or alter Revit neighbours in the folder: a.0001.rvt backups, a.rvt.lock / central-model lock dirs, other .rvt files. Synthetic."""
import os, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def snap(d):
    out = {}
    for r, ds, fs in os.walk(d):
        for n in fs + ds:
            p = os.path.join(r, n); out[os.path.relpath(p, d)] = open(p, "rb").read() if os.path.isfile(p) else None
    return out

def test_neighbours_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    w = tmp_path / "w"; w.mkdir(); f = str(w / "a.rvt"); open(f, "wb").write(b"orig" * 5000)
    open(w / "a.0001.rvt", "wb").write(b"bk1"); open(w / "a.0002.rvt", "wb").write(b"bk2"); open(w / "other.rvt", "wb").write(b"o")
    open(w / "a.rvt.lock", "wb").write(b"lk"); os.mkdir(w / "a_backup"); open(w / "a_backup" / "x.dat", "wb").write(b"d")
    os.mkdir(w / "a.rvt.slock"); open(w / "a.rvt.slock" / "u", "wb").write(b"u")
    before = snap(str(w)); before.pop("a.rvt")
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        sg.save(d, b"new" * 7000, {"modified": ["file"]})
    after = snap(str(w)); assert open(f, "rb").read() == b"new" * 7000; after.pop("a.rvt")
    assert after == before, sorted(set(before) ^ set(after)) or "content differs"
