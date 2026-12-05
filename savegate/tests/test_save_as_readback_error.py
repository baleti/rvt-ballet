"""469: save_as: an OSError reading the copy back AFTER the rename must not say 'nothing was written'. Synthetic."""
import os, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def test_save_as_readback_oserror_message(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(b"orig" * 5000); g = str(tmp_path / "b.bin")
    def bad(dest, nb): raise OSError(5, "Input/output error")
    monkeypatch.setattr(sg.core, "_finish_check", bad)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        with pytest.raises(sg.DiskError) as ei: sg.save_as(d, b"new", g, {"modified": ["file"]})
    assert "WAS written" in str(ei.value) and "nothing was written" not in str(ei.value), str(ei.value)
    assert open(g, "rb").read() == b"new" and open(f, "rb").read() == b"orig" * 5000
