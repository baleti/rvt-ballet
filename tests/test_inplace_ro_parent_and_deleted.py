"""in-place edit when (a) the PARENT directory is read-only (0555, file itself writable) and (b) the source file was deleted before the save: no traceback, nothing corrupted, original bytes intact in (a), no file resurrected garbage in (b), no stray temp files. Outcome in (a) may be saved (in-place overwrite needs no new dir entry) or refused; both must leave a complete valid file. Small file. python tests/test_inplace_ro_parent_and_deleted.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob, stat
S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2024/*Construction-DefaultMetric.rte'))) or [None])[0]
if not S: print('sample absent: skipped'); sys.exit(0)
if os.geteuid() == 0: print('root ignores dir modes: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
def run(D, P):
    G = T + '/gate' + os.path.basename(D) + '.json'; open(G, 'w').write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_JOURNAL=T + '/j' + os.path.basename(D), SAVEGATE_CACHE=T + '/c' + os.path.basename(D), RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=G)
    return subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '281147', 'Comments', 'rodir'], capture_output=True, text=True, env=env, timeout=900)
try:
    src_sha = sha(S)
    D = T + '/a'; os.makedirs(D); P = D + '/m.rte'; shutil.copy(S, P); os.chmod(D + '/', 0o755); os.chmod(D, 0o755)
    b = sha(P); os.chmod(D, 0o555)
    r = run(D, P); os.chmod(D, 0o755)
    a = sha(P); strays = [f for f in os.listdir(D) if f.endswith(('.tmp', '.part', '.sgtmp'))]
    ok = 'Traceback' not in r.stderr and not strays and (a == b if r.returncode != 0 else a != b)
    print('ro parent rc', r.returncode, 'changed', a != b, 'strays', strays, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-160:])
    if not ok: fails.append('ro_parent')
    D = T + '/b'; os.makedirs(D); P = D + '/m.rte'; os.symlink(S, D + '/dangling.rte'); os.unlink(D + '/dangling.rte')
    r = run(D, P); gone = not os.path.exists(P); strays = [f for f in os.listdir(D) ]
    ok = r.returncode != 0 and 'Traceback' not in r.stderr and gone and not strays
    print('deleted src rc', r.returncode, 'recreated', not gone, 'strays', strays, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-160:])
    if not ok: fails.append('deleted')
    assert sha(S) == src_sha, 'corpus sample changed'
finally:
    for d in glob.glob(T + '/*'): os.chmod(d, 0o755) if os.path.isdir(d) else None
    shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('ro parent / deleted ok')
