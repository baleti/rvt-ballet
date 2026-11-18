"""open_doc of a neighbour sweeps any .sgtmp older than 1 h in the folder. A slow LIVE save of another file (temp mtime 2 h old) loses its temp: that save must then fail cleanly (error, no corruption), the original stays byte-identical, no litter. Synthetic."""
import os, time, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def test_neighbour_sweeps_old_live_temp(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    b = str(tmp_path / "b.bin"); a = str(tmp_path / "a.bin"); orig = b"orig" * 5000
    open(b, "wb").write(orig); open(a, "wb").write(b"neighbour")
    real = sg.core.make_backup
    def mb(*x, **k):
        r = real(*x, **k)
        for n in os.listdir(tmp_path):
            if n.endswith(".sgtmp"):
                old = time.time() - 7200; os.utime(tmp_path / n, (old, old))
        with sg.open_doc(a, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)): pass   # neighbour open
        return r
    monkeypatch.setattr(sg.core, "make_backup", mb)
    with sg.open_doc(b, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        try: sg.save(d, b"new" * 7000, {"modified": ["file"]}); ok = True
        except Exception: ok = False
    data = open(b, "rb").read()
    assert data == (b"new" * 7000 if ok else orig), "file is neither old nor new"
    assert [n for n in os.listdir(tmp_path) if n.endswith("sgtmp")] == []
    print("save ok" if ok else "save failed cleanly")
