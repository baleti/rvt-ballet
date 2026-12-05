"""61: a POSIX file name that is not valid UTF-8 (lone surrogate in Python) goes through open/save/restore/journal without crashing midway."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter
pytestmark = pytest.mark.skipif(sys.platform in ('win32', 'darwin'), reason='needs a file system that stores raw bytes')


def test_bad_name_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    name = os.fsdecode(b'caf\xe9-\xff.bin'); f = os.path.join(str(tmp_path), name)
    open(f, 'wb').write(b'orig')
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        r = sg.save(d, b'new', {'modified': ['file']})
        sg.save_as(d, b'copy', f + '.copy', {'modified': ['file']})
    assert open(f, 'rb').read() == b'new' and open(r.backup, 'rb').read() == b'orig'
    sg.restore(f); assert open(f, 'rb').read() == b'orig'
    assert sg.list_backups(f)
