"""c1x-rvtadd 229: the lab ADD tools (rvt_layout_guard.atomic_commit) read the base several times. A base modified after the process started (Revit save,
sync, another tool) must make the commit refuse. Deterministic trigger: a wrapper patches rvt_layout_guard.elemtable_add_bad (called inside atomic_commit)
to bump the base mtime first. Level ADD on the Revit 2023 witness base. Without the guard the output is published."""
import hashlib, os, subprocess, sys, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen4.py')
W = os.path.expanduser(os.environ.get('WIT23', '~/c1x-opusadds-work/wit23')); A = os.path.join(W, 'A.rvt')
if not os.path.exists(A): print('skip: no witness base'); sys.exit(0)
WRAP = '''import sys, os, runpy
tool, base = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(tool))
import rvt_layout_guard as LG
_o = LG.elemtable_add_bad
def _w(b, p):
    st = os.stat(base); os.utime(base, ns=(st.st_atime_ns, st.st_mtime_ns + 60 * 10**9)); return _o(b, p)
LG.elemtable_add_bad = _w
sys.argv = [tool] + sys.argv[2:]
runpy.run_path(tool, run_name='__main__')
'''
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
with tempfile.TemporaryDirectory() as d:
    base = d + '/b.rvt'; shutil.copy(A, base); h = sha(base)
    open(d + '/w.py', 'w').write(WRAP)
    r = subprocess.run([sys.executable, d + '/w.py', os.path.abspath(TOOL), base, d + '/o.rvt', 'L23 test', '55'], capture_output=True, text=True, timeout=1500)
    msg = (r.stdout + r.stderr).strip()[-300:]; print('rc', r.returncode, msg)
    assert sha(base) == h, 'base bytes changed'
    assert r.returncode != 0 and 'modified after this ADD started' in msg, 'mid-build base change not refused: ' + msg
    assert not os.path.exists(d + '/o.rvt') and not [n for n in os.listdir(d) if n.startswith('.')], os.listdir(d)
print('OK')
