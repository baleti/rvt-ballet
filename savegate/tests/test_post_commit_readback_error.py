"""468: an OSError while reading the file back AFTER the rename must not be reported as 'original untouched': the previous version is restored from its backup and the error says so. Synthetic."""
import os, pytest
import savegate as sg
from savegate.adapters import RawAdapter

def test_readback_oserror_restores(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEGATE_CACHE", str(tmp_path / "c")); monkeypatch.setenv("SAVEGATE_JOURNAL", str(tmp_path / "j")); monkeypatch.setenv("SAVEGATE_BACKUPS", "cache")
    f = str(tmp_path / "a.bin"); open(f, "wb").write(b"orig" * 5000)
    def bad(dest, nb): raise OSError(5, "Input/output error")
    monkeypatch.setattr(sg.core, "_finish_check", bad)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        with pytest.raises(sg.DiskError) as ei: sg.save(d, b"new", {"modified": ["file"]})
    assert "previous version was restored" in str(ei.value), str(ei.value)
    assert open(f, "rb").read() == b"orig" * 5000
