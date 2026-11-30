"""c1x-rvtadd 228: rvt_add_clone reads the seed ~6 times; if the input file is rewritten while the build runs, the output would be assembled from two
versions. The tool now compares (inode, size, mtime_ns) of the seed at start and right before publishing and refuses. Deterministic trigger: a wrapper
makes gc.collect() (called once, after commit, before the final check) append a byte-neutral touch (utime) to the seed. Without the guard this publishes."""
import os, sys, subprocess, tempfile, hashlib, shutil
F = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_clone.py')
if not os.path.exists(F): print('skip'); sys.exit(0)
WRAP = '''import sys, os, gc, runpy
seed, out = sys.argv[2], sys.argv[3]
_orig = gc.collect; _done = []
def _c(*a):
    if not _done: _done.append(1); st = os.stat(seed); os.utime(seed, ns=(st.st_atime_ns, st.st_mtime_ns + 7000000000))
    return _orig(*a)
gc.collect = _c
sys.argv = [sys.argv[1], seed, out, '--src', '975217']
runpy.run_path(sys.argv[0], run_name='__main__')
'''
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
with tempfile.TemporaryDirectory() as d:
    src = d + '/s.rvt'; shutil.copy(F, src); h = sha(src)
    open(d + '/w.py', 'w').write(WRAP)
    r = subprocess.run([sys.executable, d + '/w.py', TOOL, src, d + '/o.rvt'], capture_output=True, text=True, env=dict(os.environ, RVT_ADD_PROFILE_B_MULTI='1', RVT_CORE_NOCACHE='1'))
    msg = (r.stdout + r.stderr).strip()[-300:]
    print('rc', r.returncode, msg)
    assert sha(src) == h, 'seed bytes changed'
    assert r.returncode != 0 and 'changed while' in msg, 'mid-build seed change was not refused: ' + msg
    assert not os.path.exists(d + '/o.rvt'), 'output published from a changed seed'
    assert not [n for n in os.listdir(d) if n.startswith('.')], os.listdir(d)
print('OK')
