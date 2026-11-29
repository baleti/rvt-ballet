"""c3x-opusdiag 2026-11-29 queue 90: rvt_publish.publish_new on a file system without hard links claimed OUT with an empty O_EXCL placeholder and
then os.replace()d the build onto it; a SIGKILL between the two left a 0-byte OUT (looks like a corrupt model, and blocks a rerun as 'exists').
Simulated: os.link fails (EPERM, as on vfat/SMB) and the process dies (os._exit) at os.replace. After the fix the exclusive rename
(renameat2 RENAME_NOREPLACE) publishes the whole file in one step, so OUT is either absent or complete. Synthetic data only."""
import os, subprocess, sys, tempfile, pytest
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHILD = r'''
import os, sys, errno
sys.path.insert(0, os.path.join(sys.argv[1], 'tools')); import rvt_publish
def nolink(*a, **k): raise OSError(errno.EPERM, 'no hard links here')
os.link = nolink
os.replace = lambda *a, **k: os._exit(9)      # SIGKILL stand-in at the window
try: rvt_publish.publish_new(sys.argv[2], sys.argv[3])
except rvt_publish.OutputExists: sys.exit(3)
'''
def _run(tmp, out):
    return subprocess.run([sys.executable, '-c', CHILD, H, tmp, out], capture_output=True, text=True)
@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='renameat2 is Linux only')
def test_kill_in_publish_never_leaves_empty_output():
    d = tempfile.mkdtemp(); t = os.path.join(d, 'b.part'); o = os.path.join(d, 'o.rvt')
    open(t, 'wb').write(b'x' * 4096)
    _run(t, o)
    assert not os.path.exists(o) or os.path.getsize(o) == 4096, 'empty placeholder left at OUT'
@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='renameat2 is Linux only')
def test_no_link_path_still_refuses_existing_output():
    d = tempfile.mkdtemp(); t = os.path.join(d, 'b.part'); o = os.path.join(d, 'o.rvt')
    open(t, 'wb').write(b'new'); open(o, 'wb').write(b'keep')
    r = _run(t, o)
    assert r.returncode == 3 and open(o, 'rb').read() == b'keep' and os.path.exists(t)
def test_fallback_when_noreplace_unsupported(monkeypatch):
    sys.path.insert(0, os.path.join(H, 'tools')); import rvt_publish as P, errno
    monkeypatch.setattr(P.os, 'link', lambda *a, **k: (_ for _ in ()).throw(OSError(errno.EPERM, 'x')))
    monkeypatch.setattr(P, '_rename_noreplace', lambda s, d: 'unsupported')
    d = tempfile.mkdtemp(); t = os.path.join(d, 'b.part'); o = os.path.join(d, 'o.rvt'); open(t, 'wb').write(b'new')
    P.publish_new(t, o); assert open(o, 'rb').read() == b'new' and not os.path.exists(t)
    t2 = os.path.join(d, 'c.part'); open(t2, 'wb').write(b'2')
    with pytest.raises(P.OutputExists): P.publish_new(t2, o)
    assert open(o, 'rb').read() == b'new'
