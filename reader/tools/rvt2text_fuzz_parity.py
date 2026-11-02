"""rvt2text_fuzz_parity.py SAMPLE... : per sample 6 damaged copies (flip 5 / 40 bytes, truncation; 2 seeds), rvt2text native vs RVT_NOFAST=1 with RVT_NOCACHE=1 and a 120 s limit; compares exit code and stdout.
Prints counts equal / DIFF / hang / crash (rc not in 0,2,3,4 or traceback). Use small samples only."""
import os, sys, random, subprocess, tempfile, collections
W = tempfile.mkdtemp(); C = collections.Counter(); R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rvt2text.py'); random.seed(64)
def run(p, nofast):
    e = dict(os.environ, RVT_NOCACHE='1')
    if nofast: e['RVT_NOFAST'] = '1'
    try: r = subprocess.run([sys.executable, R, p], capture_output=True, text=True, env=e, timeout=120)
    except subprocess.TimeoutExpired: return 'HANG', ''
    return r.returncode, r.stdout + ('TB' if 'Traceback' in r.stderr else '')
for f in sys.argv[1:]:
    b = open(f, 'rb').read()
    for k, mode in enumerate(('flip5', 'flip40', 'trunc') * 2):
        c = bytearray(b)
        if mode == 'trunc': c = c[:random.randint(600, len(c) - 1)]
        else:
            for _ in range(5 if mode == 'flip5' else 40): c[random.randrange(len(c))] ^= 1 << random.randrange(8)
        p = '%s/%d.rvt' % (W, k); open(p, 'wb').write(c)
        a = run(p, False); n = run(p, True)
        if 'HANG' in (a[0], n[0]): C['hang'] += 1
        elif a[0] not in (0, 2, 3, 4) or n[0] not in (0, 2, 3, 4) or a[1].endswith('TB') or n[1].endswith('TB'): C['crash'] += 1; print('CRASH', mode, a[0], n[0])
        elif a == n: C['equal'] += 1
        else: C['DIFF'] += 1; print('DIFF', mode, a[0], n[0], len(a[1]), len(n[1]))
print(dict(C))
