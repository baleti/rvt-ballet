"""imap_failfast must not wait for ever on a forked pool worker that is deadlocked (0 CPU, e.g. a futex inherited mid-operation from a
threaded parent): seen 2026-11-22 as a 21-minute hang of an in-place SAVE! (c3x-opusjudge). A CPU-busy task longer than the stall window
must still finish. Synthetic, no model file. python3 tests/test_pool_stall.py"""
import os, sys, subprocess, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CHILD = r'''
import sys, time, threading, multiprocessing as mp
sys.path.insert(0, %r)
from rvtballet.elemindex import imap_failfast
def stuck(x):
    l = threading.Lock(); l.acquire(); l.acquire()      # blocks for ever, uses no CPU
def busy(x):
    t = time.time(); n = 0
    while time.time() - t < 6: n += 1
    return x
fn = stuck if sys.argv[1] == 'stuck' else busy
with mp.get_context('fork').Pool(2) as pool:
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
print('pool stall guard ok (deadlocked worker -> RuntimeError, busy 6 s task with 3 s window -> result)')
