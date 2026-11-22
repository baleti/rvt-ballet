"""imap_failfast must not wait for ever on a forked pool worker that is deadlocked (0 CPU, e.g. a futex inherited mid-operation from a
threaded parent): seen 2026-11-22 as a 21-minute hang of an in-place SAVE! (c3x-opusjudge). A CPU-busy task longer than the stall window
must still finish. Synthetic, no model file. python3 tests/test_pool_stall.py"""
import os, sys, subprocess, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CHILD = r'''
import sys, time, threading, multiprocessing as mp
sys.path.insert(0, %r)
from rvtballet.elemindex import imap_failfast, sigterm_default
import signal
if len(sys.argv) > 2 and sys.argv[2].startswith('cli'): signal.signal(signal.SIGTERM, lambda *a: sys.exit(3))      # like the CLI (stable.py): SIGTERM -> SystemExit, inherited by forked workers
def stuck(x):      # C-level futex (pthread mutex locked twice): like the real deadlock, no Python signal handler can run in it
    import ctypes; libc = ctypes.CDLL(None); m = ctypes.create_string_buffer(64); libc.pthread_mutex_init(m, None); libc.pthread_mutex_lock(m); libc.pthread_mutex_lock(m)
def busy(x):
    t = time.time(); n = 0
    while time.time() - t < 6: n += 1
    return x
fn = stuck if sys.argv[1] == 'stuck' else busy
with mp.get_context('fork').Pool(2, **({'initializer': sigterm_default} if len(sys.argv) > 2 and sys.argv[2] == 'cli' else {})) as pool:
    try: print('RESULT', list(imap_failfast(pool, fn, [1, 2], poll=1.0)))
    except RuntimeError as e: print('RAISED', e)
''' % ROOT
env = dict(os.environ, RVTBALLET_POOL_STALL_SEC='3')
t = time.time()
try: r = subprocess.run([sys.executable, '-c', CHILD, 'stuck'], env=env, capture_output=True, text=True, timeout=60); out = r.stdout
except subprocess.TimeoutExpired: out = 'HUNG'
assert 'RAISED' in out and 'no CPU' in out, out[-300:]
assert time.time() - t < 30, time.time() - t
r = subprocess.run([sys.executable, '-c', CHILD, 'busy'], env=env, capture_output=True, text=True, timeout=60)
assert 'RESULT [1, 2]' in r.stdout, (r.stdout + r.stderr)[-300:]
t = time.time()      # CLI case: inherited Python SIGTERM handler; Pool.terminate() must still end a deadlocked worker (initializer sigterm_default)
try: r = subprocess.run([sys.executable, '-c', CHILD, 'stuck', 'cli'], env=env, capture_output=True, text=True, timeout=60); out = r.stdout
except subprocess.TimeoutExpired: out = 'HUNG'
assert 'RAISED' in out and time.time() - t < 45, (out[-300:], time.time() - t)
t = time.time()      # control: same CLI handler WITHOUT the initializer must hang (proves the case reproduces the 10.8 h convert hang)
p = subprocess.Popen([sys.executable, '-c', CHILD, 'stuck', 'cli-nofix'], env=env, stdout=subprocess.PIPE, text=True, start_new_session=True)
try: p.communicate(timeout=20); hung = False
except subprocess.TimeoutExpired: os.killpg(p.pid, 9); p.communicate(); hung = True
assert hung, 'control did not hang: the test no longer reproduces the deadlock'
import re      # every fork Pool in the save/convert paths passes the initializer
for f in ('rvtballet/build.py', 'rvtballet/segedit.py'):
    src = open(os.path.join(ROOT, f)).read()
    for m in re.finditer(r"get_context\('fork'\)\.Pool\(([^)]*)\)", src): assert 'initializer=' in m.group(1), (f, m.group(0))
print('pool stall guard ok (deadlocked worker -> RuntimeError, busy 6 s task with 3 s window -> result)')
