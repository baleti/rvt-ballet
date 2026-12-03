"""in-place --set-num Width Factor (Revit range 0.1..10) on a TextNoteType of the Autodesk Construction .rte of 2024, 2025, 2026 (YEARS env): out-of-range values (0, 0.0999, 10.01, 400, -1) are refused and the file stays byte-identical (no backup written); in-range 1.5 is saved (file changes, OUTDIR keeps it for a Revit judge). Offline, <3 GB. python tests/test_inplace_widthfactor_range_years.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
OUT = os.environ.get('OUTDIR'); T = tempfile.mkdtemp(); fails = []; EID = '299519'
try:
    for y in os.environ.get('YEARS', '2024,2025,2026').split(','):
        S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/%s/*Construction-DefaultMetric.rte' % y))) or [None])[0]
        if not S: print(y, 'sample absent: skipped'); continue
        D = T + '/' + y; os.makedirs(D); P = D + '/m.rte'; shutil.copy(S, P); h0 = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"%s": "open"}}' % y)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json', RVTBALLET_EDIT_BACKEND='rvtedit')
        run = lambda v: subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-num', EID, 'Width Factor', v], capture_output=True, text=True, env=env, timeout=900)
        for v in ('0', '0.0999', '10.01', '400', '-1'):
            r = run(v); ok = r.returncode != 0 and sha(P) == h0 and 'Traceback' not in r.stderr
            print(y, 'value', v, 'rc', r.returncode, 'unchanged', sha(P) == h0, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-140:] if not ok else '')
            if not ok: fails.append((y, v))
        r = run('1.5'); h1 = sha(P); ok = r.returncode == 0 and h1 != h0
        print(y, 'value 1.5 rc', r.returncode, 'changed', h1 != h0, 'OK' if ok else 'FAIL', (r.stdout + r.stderr).strip()[-140:] if not ok else '')
        if not ok: fails.append((y, '1.5'))
        elif OUT: os.makedirs(OUT, exist_ok=True); shutil.copy(S, OUT + '/ctl%s.rte' % y); shutil.copy(P, OUT + '/wf%s.rte' % y)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('width factor range years ok')
