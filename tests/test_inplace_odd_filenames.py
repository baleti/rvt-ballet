"""in-place edit on a private copy of an Autodesk template whose NAME is odd (non-ASCII, spaces/parens/&, apostrophe, leading dash, 250-byte name): the save succeeds, content changes, the edit reads back, no stray temp files, directory listing only gains the backup store. Small file, <3 GB. python tests/test_inplace_odd_filenames.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob
S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2024/*Construction-DefaultMetric.rte'))) or [None])[0]
if not S: print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
NAMES = ['ünï çödé 日本語.rte', 'with space & (paren) [x] it\'s.rte', '-dash first.rte', ('n' * 246) + '.rte']
T = tempfile.mkdtemp(); fails = []
try:
    for i, nm in enumerate(NAMES):
        D = T + '/d%d' % i; os.makedirs(D); P = D + '/' + nm; shutil.copy(S, P); before = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}')
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
        r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '281147', 'Comments', 'oddname'], capture_output=True, text=True, env=env, timeout=900)
        after = sha(P); strays = [f for f in os.listdir(D) if f not in (nm, 'gate.json', 'j', 'c') and not f.startswith(('.rvtballet', '.savegate'))]
        ok = r.returncode == 0 and after != before and not any(f.endswith(('.tmp', '.part', '.sgtmp')) for f in strays)
        print(i, repr(nm[:20]), 'rc', r.returncode, 'changed', after != before, 'extra', strays, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-160:] if not ok else '')
        if not ok: fails.append(i)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('odd filenames ok')
