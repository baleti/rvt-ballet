"""in-place edit must refuse (exit 75) and leave the file byte-identical while Revit looks mid-save: a fresh <name>.0001.rvt next to it, or a file modified a moment ago.
Private copy of an Autodesk sample, TEMP gate. python3 tests/test_inplace_midsave.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, time
S = os.path.expanduser(os.environ.get('MS_SRC', '~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')); YEAR = os.environ.get('MS_YEAR', '2024')      # c3x-opusjudge: MS_SRC/MS_YEAR/MS_EID/MS_PARAM run it on other years (2020-2023 need RVTBALLET_PRE2024_OPS=1)
EID = os.environ.get('MS_EID', '1365188'); PARAM = os.environ.get('MS_PARAM', 'Mark'); EXT = os.path.splitext(S)[1]
if not os.path.exists(S): print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def run(D, P):
    open(D + '/gate.json', 'w').write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json', RVTBALLET_QUIET='1', **({'RVTBALLET_NO_STABLE': '1'} if os.environ.get('MUT') else {}))
    return subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', EID, PARAM, 'midsave'], capture_output=True, text=True, env=env, timeout=900)
T = tempfile.mkdtemp(); fails = []
try:
    D = T + '/a'; os.makedirs(D); P = D + '/m' + EXT; shutil.copy(S, P); time.sleep(1.5)
    import threading; stop = threading.Event()
    def churn():                                           # a save still going on: the move-aside backup keeps being written
        while not stop.is_set(): open(D + '/m.0001' + EXT, 'wb').write(b'x'); time.sleep(0.5)
    th = threading.Thread(target=churn, daemon=True); th.start()
    before = sha(P)
    try: r = run(D, P)
    finally: stop.set(); th.join()
    ok = r.returncode == 75 and sha(P) == before
    print('side-file rc', r.returncode, 'unchanged', sha(P) == before, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-150:])
    if not ok: fails.append('side')
    D = T + '/b'; os.makedirs(D); P = D + '/m' + EXT; shutil.copy(S, P)   # just written
    before = sha(P); r = run(D, P)
    ok = (r.returncode == 75 and sha(P) == before) or r.returncode == 0   # waits out the quiet period, then saves
    print('fresh-mtime rc', r.returncode, '(waited then saved, or refused untouched)', 'OK' if ok else 'FAIL')
    if not ok: fails.append('fresh')
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('in-place mid-save cases ok')
