"""SIGINT / SIGTERM / SIGHUP delivered while a save is in flight (before the rename): the original is intact and complete, and the next save works (orphans, if any, are swept)."""
import os, sys, signal, subprocess, time, hashlib, pytest
HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = r'''
import os, sys, time, signal
signal.signal(signal.SIGINT, signal.default_int_handler); signal.signal(signal.SIGHUP, signal.SIG_DFL); signal.signal(signal.SIGTERM, signal.SIG_DFL)   # a parent started by nohup / as a background job hands down SIG_IGN, and the test would then sleep through the signal (30 s) and finish the save
sys.path.insert(0, sys.argv[1])
import savegate as sg
from savegate import atomic
from savegate.adapters import RawAdapter
real = atomic.commit_temp
def slow(*a, **k):
    open(sys.argv[3], 'w').write('x'); time.sleep(30); return real(*a, **k)
atomic.commit_temp = slow
import savegate.core as core
if hasattr(core, 'atomic'): core.atomic.commit_temp = slow
cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)
with sg.open_doc(sys.argv[2], RawAdapter(), cfg) as d: sg.save(d, b'NEW' * 100000, {'modified': ['file']})
'''

@pytest.mark.parametrize('sig', [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_signal_before_rename(tmp_path, sig):
    env = dict(os.environ, SAVEGATE_CACHE=str(tmp_path / 'c'), SAVEGATE_JOURNAL=str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; orig = b'OLD' * 100000; f.write_bytes(orig); flag = tmp_path / 'flag'
    p = subprocess.Popen([sys.executable, '-c', CHILD, os.path.join(HERE, '..'), str(f), str(flag)], env=env, stderr=subprocess.DEVNULL)
    for _ in range(300):
        if flag.exists(): break
        time.sleep(0.05)
    assert flag.exists(), 'child never reached the commit point'
    p.send_signal(sig); p.wait(120)      # the child sleeps 30 s at the commit point; 30 s here flaked under a 2 h loaded run (TimeoutExpired), a real hang still fails at 120
    assert f.read_bytes() == orig
    litter = [x for x in os.listdir(tmp_path) if x not in ('a.bin', 'c', 'j', 'flag')]
    sub = subprocess.run([sys.executable, '-c', CHILD.replace('time.sleep(30)', 'pass'), os.path.join(HERE, '..'), str(f), str(tmp_path / 'f2')], env=env, capture_output=True)
    assert sub.returncode == 0, sub.stderr[-300:]
    assert f.read_bytes() == b'NEW' * 100000
    assert not [x for x in os.listdir(tmp_path) if x.endswith(('.part', '.tmp')) or '.sgtmp' in x], (litter, os.listdir(tmp_path))
