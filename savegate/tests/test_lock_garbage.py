"""A damaged or hostile lock file (non-object JSON, strings where numbers belong, huge pid, NUL bytes, binary) never crashes SAVE! with a raw exception: it is taken over as stale or reported as Locked."""
import os, sys, json, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.errors import SaveError
from savegate.guard import _lock_path
from savegate.adapters import RawAdapter

RAW = [b'[]', b'"x"', b'null', b'5', b'{"pid": "abc"}', b'{"pid": null, "host": null}', b'{"pid": 99999999999999999999, "host": "%s"}', b'{"pid": -1, "host": "%s"}', b'{"pid": 1.5, "host": "%s"}',
       b'{"time": "yesterday"}', b'{"time": [1]}', b'{"pid": [1], "host": "%s"}', b'\x00\x00\x00', b'\xff\xfe\x00{', b'{"pid": 4242, "time": 1e999}', b'{']


@pytest.mark.parametrize('raw', RAW)
def test_garbage_lock(tmp_path, monkeypatch, raw):
    import socket
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig'); lp = _lock_path(str(f))
    raw = raw.replace(b'%s', socket.gethostname().encode()) if b'%s' in raw else raw
    open(lp, 'wb').write(raw); old = os.stat(lp).st_mtime; os.utime(lp, (old - 3600, old - 3600))
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        try: sg.save(d, b'new', {'modified': ['file']})
        except SaveError: pass                                           # Locked / DiskError are fine; anything else (ValueError, AttributeError, TypeError...) fails the test
    assert f.read_bytes() in (b'orig', b'new')
