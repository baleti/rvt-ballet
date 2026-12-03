"""product CLI edit -o naming the INPUT (same path, hard link, absolute symlink, relative symlink, path with ..), with and without --overwrite-output, on a copy of the Autodesk Construction .rte of 2024, 2025, 2026 (YEARS env): every attempt refused (rc != 0), input sha unchanged, directory listing unchanged. Offline, <3 GB. python tests/test_edit_output_is_input_years.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, glob
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
T = tempfile.mkdtemp(); fails = []; n = 0
try:
    for y in os.environ.get('YEARS', '2024,2025,2026').split(','):
        S = (sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/%s/*Construction-DefaultMetric.rte' % y))) or [None])[0]
        if not S: print(y, 'sample absent: skipped'); continue
        D = T + '/' + y; os.makedirs(D + '/sub'); P = D + '/m.rte'; shutil.copy(S, P); h0 = sha(P)
        os.link(P, D + '/hard.rte'); os.symlink(P, D + '/abs.rte'); os.symlink('m.rte', D + '/rel.rte')
        before = sorted(os.listdir(D)); env = dict(os.environ, RVTBALLET_EDIT_BACKEND='rvtedit')
        for name, out in (('same', P), ('hard', D + '/hard.rte'), ('abs', D + '/abs.rte'), ('rel', D + '/rel.rte'), ('dotdot', D + '/sub/../m.rte')):
            for ow in ([], ['--overwrite-output']):
                r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--set-string', '281147', 'Comments', 'selfout', '-o', out] + ow, capture_output=True, text=True, env=env, timeout=900); n += 1
                ok = r.returncode != 0 and sha(P) == h0 and sorted(os.listdir(D)) == before and 'Traceback' not in r.stderr
                if not ok: fails.append((y, name, bool(ow))); print(y, name, ow, 'rc', r.returncode, 'FAIL', (r.stdout + r.stderr).strip()[-140:])
        print(y, 'done')
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('output is input refused: %d of %d' % (n, n))
