"""in-place edit on a private copy of an Autodesk sample (TEMP gate): file mode (0640, 0600) survives the save and the content changes (backup content is not checked here). python tests/test_inplace_mode_preserved.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, stat
S = os.path.expanduser('~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
if not os.path.exists(S): print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    for mode in (0o640, 0o600):
        D = T + '/%o' % mode; os.makedirs(D); P = D + '/m.rvt'; shutil.copy(S, P); os.chmod(P, mode); before = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}')
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
        r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '1365188', 'Mark', 'modetest'], capture_output=True, text=True, env=env, timeout=900)
        m = stat.S_IMODE(os.stat(P).st_mode); saved = sha(P) != before
        ok = r.returncode == 0 and saved and m == mode
        print('mode %o' % mode, 'rc', r.returncode, 'saved', saved, 'mode after %o' % m, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-120:] if not ok else '')
        if not ok: fails.append('%o' % mode)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('mode preserved ok')
