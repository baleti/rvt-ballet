"""Binary (non-UTF-8) lock file held by someone else: acquire raises Locked (not UnicodeDecodeError), lock file untouched."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import guard
from savegate.errors import Locked


def test_binary_lock_is_locked_not_crash(tmp_path):
    f = tmp_path / 'a.bin'; f.write_bytes(b'x')
    lk = guard.Lock(str(f)) if hasattr(guard, 'Lock') else None
    assert lk is not None
    open(lk.lp, 'wb').write(b'\x00\xff not json')
    with pytest.raises(Locked): lk.acquire()
    assert open(lk.lp, 'rb').read() == b'\x00\xff not json'
