import os, pytest
from savegate import core
from savegate.errors import Conflict, SaveError


def _patch(monkeypatch, path, times):
    import savegate.ioretry as io
    real = io.read_bytes; n = {'c': 0}
    def torn(p):
        n['c'] += 1; b = real(p)
        if n['c'] <= times: open(p, 'ab').write(b'x' * 10); os.utime(p, None)      # another program finishes a write during our read
        return b
    monkeypatch.setattr(io, 'read_bytes', torn); return n


def test_file_changing_during_every_load_attempt_is_refused(tmp_path, monkeypatch):
    f = tmp_path / 'a.dwg'; f.write_bytes(b'AC1032' + b'\0' * 100); _patch(monkeypatch, str(f), 99)
    with pytest.raises(Conflict): core.open_doc(str(f), journal=False)


def test_file_changing_once_is_reloaded_not_paired_with_new_mtime(tmp_path, monkeypatch):
    f = tmp_path / 'a.dwg'; f.write_bytes(b'AC1032' + b'\0' * 100); n = _patch(monkeypatch, str(f), 1)
    try: core.open_doc(str(f), journal=False)
    except Conflict: pytest.fail('a single change must be retried')
    except SaveError: pass            # the dummy bytes are no real drawing; only the retry matters here
    assert n['c'] == 2
