"""51: restore() takes the same lock as save(): while a saver holds it, restore is refused (Locked) and the file is untouched."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.guard import Lock
from savegate.errors import Locked
from savegate.adapters import RawAdapter


def test_restore_waits_out_a_saver(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v1')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'v2', {'modified': ['file']})
    held = Lock(os.path.realpath(str(f))); held.acquire()
    try:
        monkeypatch.setattr(Lock, 'acquire', _fast(Lock.acquire))
        with pytest.raises(Locked): sg.restore(str(f))
        assert f.read_bytes() == b'v2'
    finally: held.release()
    sg.restore(str(f)); assert f.read_bytes() == b'v1'


def _fast(orig):
    def acq(self, *a, **k):
        self.stale_after = 6 * 3600
        return orig(self, *a, **k)
    return acq
