"""in-place set_string Comments twice (same value) on a private copy of the Autodesk Construction .rte of each year (YEARS env, default 2024,2025,2026): second save refuses or leaves the file byte-identical to the state after the first save; first save changes the file. Outputs kept in OUTDIR env (for a Revit judge). Offline, small (<3 GB). python tests/test_inplace_noop_second_save_rte.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
OUT = os.environ.get('OUTDIR'); T = tempfile.mkdtemp(); fails = []
try:
    for y in os.environ.get('YEARS', '2024,2025,2026').split(','):
        S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/%s/*Construction-DefaultMetric.rte' % y))) or [None])[0]
        if not S: print(y, 'sample absent: skipped'); continue
        D = T + '/' + y; os.makedirs(D); P = D + '/m.rte'; shutil.copy(S, P); h0 = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"%s": "open"}}' % y)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
        run = lambda: subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '281147', 'Comments', 'noop2'], capture_output=True, text=True, env=env, timeout=900)
        r1 = run(); h1 = sha(P); r2 = run(); h2 = sha(P)
        ok = r1.returncode == 0 and h1 != h0 and h2 == h1
        print(y, 'first rc', r1.returncode, 'changed', h1 != h0, 'second rc', r2.returncode, 'identical to first', h2 == h1, 'OK' if ok else 'FAIL', (r1.stderr + r2.stderr).strip()[-120:] if not ok else '')
        if not ok: fails.append(y)
        if OUT: os.makedirs(OUT, exist_ok=True); shutil.copy(S, OUT + '/ctl%s.rte' % y); shutil.copy(P, OUT + '/second%s.rte' % y)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('noop second save (rte) ok')
