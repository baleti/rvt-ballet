"""out-of-memory simulation: in-place edit with RLIMIT_AS below the output size (write fails with EFBIG, or SIGXFSZ kills the process) must leave the original
byte-identical and no partial file next to it; a limit above the size must succeed. Autodesk sample 2024 Construction, private copy, temp gate. python tests/test_inplace_fsize_limit.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, resource, signal
S = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(S): print('sample absent: skipped'); sys.exit(0)
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
size = os.path.getsize(S); T = tempfile.mkdtemp(); fails = []
try:
    for frac, ign in [(0.0, True), (0.1, True), (0.3, True), (30.0, True)]:
        D = os.path.join(T, '%s_%s' % (frac, ign)); os.makedirs(D); P = D + '/ip.rte'; shutil.copy(S, P); before = sha(P)
        open(D + '/gate.json', 'w').write('{"rvt": {"2024": "open"}}')
        env = dict(os.environ, SAVEGATE_JOURNAL=D + '/j', SAVEGATE_CACHE=D + '/c', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=D + '/gate.json')
        lim = int(max(size * frac * 1000, 2**24)) if frac < 30 else 2**36   # address-space cap: tiny/small must fail, large must succeed
        def pre():
            if ign: signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        r = subprocess.run([os.path.join(HERE, 'bin', 'rvt-ballet'), 'edit', P, '--in-place', '--set-string', '281147', 'Comments', 'x'], capture_output=True, text=True, env=env, timeout=900, preexec_fn=pre)
        left = sorted(f for f in os.listdir(D) if f not in ('gate.json', 'j', 'c', 'ip.rte') and not f.startswith('.savegate'))
        if r.returncode != 0: ok = sha(P) == before and not left and frac < 30
        else: ok = frac >= 30 and not left
        print(frac, 'ignore_xfsz', ign, 'rc', r.returncode, 'unchanged', sha(P) == before, 'stray', left, 'OK' if ok else 'FAIL', flush=True)
        if not ok: fails.append((frac, ign, r.stderr[-200:]))
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print('address-space-limit sweep ok')
