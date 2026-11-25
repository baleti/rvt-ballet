"""restore(path, which) with a negative, string or float index is a clean SaveError and changes nothing (-1 used to select the oldest backup silently, a str raised TypeError). Fails without the check."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.errors import SaveError
from savegate.adapters import RawAdapter

def test_bad_index(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v0')
    for v in (b'v1', b'v2'):
        with sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False, allow_overwrite=True)) as d: sg.save(d, v, {'modified': ['file']})
    for bad in (-1, '0', 1.0, True, None.__class__):
        with pytest.raises(SaveError): sg.restore(str(f), bad)
        assert f.read_bytes() == b'v2'
    sg.restore(str(f), 1); assert f.read_bytes() == b'v0'
