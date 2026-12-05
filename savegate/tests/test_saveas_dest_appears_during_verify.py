"""SAVE AS without overwrite: a destination that appears while the (long) verify runs must NOT be replaced (the first writer wins, nothing of it lost). Fails without the 'overwrite and exists' guard in core._save_as (the late file was replaced with a backup)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core
from savegate.errors import Exists
from savegate.adapters import RawAdapter

def test_late_destination_not_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'in.bin'; f.write_bytes(b'orig'); dest = tmp_path / 'out.bin'
    real = core._produce
    def late(doc, nb, man, d, verify):
        r = real(doc, nb, man, d, verify); dest.write_bytes(b'FIRST WRITER'); return r      # the other process finishes during our verify
    monkeypatch.setattr(core, '_produce', late)
    with sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False)) as d:
        with pytest.raises(Exists): sg.save_as(d, b'second', str(dest), {'modified': ['file']}, overwrite=False)
    assert dest.read_bytes() == b'FIRST WRITER' and f.read_bytes() == b'orig'
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith('.') and 'tmp' in p.name] == []
