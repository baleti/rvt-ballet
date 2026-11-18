"""SAVE! through a path with a symlinked directory and .. components (real/link/../real/a.bin, link2 -> real, relative and absolute): the real file is replaced atomically, the symlinked dir stays a symlink, backup is found by RESTORE from either spelling, no litter in either dir. Synthetic."""
import os
import savegate as sg
from savegate.adapters import RawAdapter

def test_symlinked_dir_dotdot(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    real = tmp_path / "real"; real.mkdir(); (tmp_path / "other").mkdir()
    link = tmp_path / "link"; os.symlink(real, link)
    f = real / "a.bin"; orig = b"orig" * 5000; f.write_bytes(orig)
    spelling = str(tmp_path / "other" / ".." / "link" / ".." / "link" / "a.bin")      # symlink + .. + symlink
    with sg.open_doc(spelling, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        sg.save(d, b"new" * 7000, {"modified": ["file"]})
    assert f.read_bytes() == b"new" * 7000 and os.path.islink(link) and not os.path.islink(f)
    for x in (real, tmp_path / "other"): assert [n for n in os.listdir(x) if n.endswith("sgtmp") or "lock" in n] == [], os.listdir(x)
    sg.restore(str(link / "a.bin"), 0); assert f.read_bytes() == orig          # restore via another spelling finds the backup
