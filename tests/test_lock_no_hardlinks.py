"""66: a file system without hard links (FAT/exFAT/some FUSE, 9p): os.link raises. Normal lock acquire/release and stale (dead pid) takeover must not need it."""
import os, sys, json, socket, subprocess, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import guard


def test_no_link_needed(tmp_path, monkeypatch):
    def nolink(*a, **k): raise OSError(95, 'Operation not supported')
    monkeypatch.setattr(os, 'link', nolink)
    f = tmp_path / 'a.bin'; f.write_bytes(b'x')
    lk = guard.Lock(str(f))
    with lk: assert os.path.exists(lk.lp)
    assert not os.path.exists(lk.lp)
    p = subprocess.Popen([sys.executable, '-c', 'pass']); p.wait()
    open(lk.lp, 'w').write(json.dumps({'pid': p.pid, 'host': socket.gethostname(), 'time': time.time()}))
    with guard.Lock(str(f)) as l2: assert l2.held
    assert not os.path.exists(lk.lp) and not [x for x in os.listdir(tmp_path) if 'stale' in x]
