"""SAVE AS to a NEW name gives the file the normal umask mode (0666 & ~umask), not mkstemp's 0600. Fails without the chmod in core._save_as."""
import os, sys, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter
pytestmark = pytest.mark.skipif(os.name == 'nt', reason='posix modes')

def test_new_file_mode_follows_umask(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'in.bin'; f.write_bytes(b'orig'); old = os.umask(0o022)
    try:
        with sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False)) as d: sg.save_as(d, b'new', str(tmp_path / 'out.bin'), {'modified': ['file']})
    finally: os.umask(old)
    assert stat.S_IMODE(os.stat(tmp_path / 'out.bin').st_mode) == 0o644
