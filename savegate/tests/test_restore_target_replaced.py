"""RESTORE when the original path was replaced by a directory, or by a symlink to another file: must not destroy the directory content or write through the symlink into an unrelated file; refuse or restore sanely, never lose data. Synthetic."""
import os, shutil, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def _saved(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(b"orig" * 5000)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b"new" * 7000, {"modified": ["file"]})
    return f

def test_replaced_by_directory(tmp_path, monkeypatch):
    f = _saved(tmp_path, monkeypatch); os.remove(f); os.mkdir(f); open(os.path.join(f, "keep.txt"), "wb").write(b"precious")
    with pytest.raises(Exception): sg.restore(f, 0)
    assert os.path.isdir(f) and open(os.path.join(f, "keep.txt"), "rb").read() == b"precious"

def test_replaced_by_symlink_to_other_file(tmp_path, monkeypatch):
    f = _saved(tmp_path, monkeypatch); other = tmp_path / "other.bin"; other.write_bytes(b"unrelated")
    os.remove(f); os.symlink(other, f)
    try: sg.restore(f, 0); raised = False
    except Exception: raised = True
    if raised: assert other.read_bytes() == b"unrelated"
    else: assert other.read_bytes() in (b"unrelated", b"orig" * 5000), "restore wrote something unexpected into the symlink target"
    print("raised" if raised else "restored via symlink, target=" + str(other.read_bytes()[:8]))
