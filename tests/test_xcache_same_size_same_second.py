"""The Python fallback record cache (rvt_xcache.get_x, used when the Rust extractor is not installed) must not serve the OLD records for a file that was replaced by another of the SAME size within the same mtime second (the key was path|size|int(mtime)). Fails without the mtime_ns/inode/ctime key (c6x-rvtwrite 165).
Needs the local synthetic 2026 scene (env S26, default ~/c6x-tmp/s26.rte); one product move builds the second file (~1 min); skipped when absent."""
import os, sys, re, shutil, subprocess, tempfile
S = os.environ.get('S26', os.path.expanduser('~/c6x-tmp/s26.rte'))
if not os.path.exists(S): print('skip'); sys.exit(0)
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')]
import rvt_xcache
rvt_xcache._F = None      # force the Python pickle-cache path
def origin(p):
    r = rvt_xcache.get_x(p)['recs']; k = [k for k in r if int(k[0]) == 303699][0]
    return re.search(r"'m_instOrigin': ([^\]]*\])", str(r[k].get('fields'))).group(1)
with tempfile.TemporaryDirectory() as t:
    b = os.path.join(t, 'b.rte'); p = subprocess.run([sys.executable, '-m', 'rvtballet', 'edit', S, '-o', b, '--move', '303699', '1', '0', '0'], capture_output=True, text=True, cwd=root, timeout=280)
    assert p.returncode == 0 and os.path.getsize(b) == os.path.getsize(S), (p.stdout + p.stderr)[-300:]
    y = os.path.join(t, 'y.rte'); shutil.copy(S, y); a0 = origin(y)
    st = os.stat(y); y2 = os.path.join(t, 'y2.rte'); shutil.copy(b, y2); os.replace(y2, y); os.utime(y, ns=(st.st_atime_ns, st.st_mtime_ns))      # same size, same mtime
    assert origin(y) == origin(b) and origin(y) != a0, ('stale records served', a0, origin(y), origin(b))
print('ok')
