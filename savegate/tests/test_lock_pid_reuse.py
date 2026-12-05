"""lock file naming (a) a LIVE unrelated pid on this host: save refused, file untouched (safe direction, blocks for up to a week); (b) a DEAD pid: taken over; (c) a live pid but the lock is older than a week (the pid is judged reused): taken over. Synthetic."""
import os, json, time, socket, subprocess, sys, pytest
import savegate as sg
from savegate.adapters import RawAdapter
from savegate.guard import _lock_path

def _doc(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(b"orig" * 5000); return f

def _lock(f, pid, age=0):
    open(_lock_path(f), "w").write(json.dumps({"pid": pid, "host": socket.gethostname(), "time": time.time() - age}))

def _save(f):
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        return sg.save(d, b"new" * 7000, {"modified": ["file"]})

def test_live_unrelated_pid_refuses(tmp_path, monkeypatch):
    f = _doc(tmp_path, monkeypatch); p = subprocess.Popen(["sleep", "30"])
    try:
        _lock(f, p.pid)
        with pytest.raises(Exception) as ei: _save(f)
        assert "another process" in str(ei.value) or "busy" in str(ei.value).lower() or "saved" in str(ei.value), str(ei.value)
        assert open(f, "rb").read() == b"orig" * 5000
    finally: p.kill(); p.wait()

def test_dead_pid_taken_over(tmp_path, monkeypatch):
    f = _doc(tmp_path, monkeypatch); p = subprocess.Popen(["true"]); p.wait(); _lock(f, p.pid)
    _save(f); assert open(f, "rb").read() == b"new" * 7000

def test_old_lock_live_pid_taken_over(tmp_path, monkeypatch):
    f = _doc(tmp_path, monkeypatch); p = subprocess.Popen(["sleep", "30"])
    try:
        _lock(f, p.pid, age=8 * 24 * 3600); _save(f); assert open(f, "rb").read() == b"new" * 7000
    finally: p.kill(); p.wait()
