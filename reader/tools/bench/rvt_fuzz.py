#!/usr/bin/env python3
"""Robustness fuzz of the rvtreader CLI: random mutants of the listed .rvt files (byte flips, truncation, zeroed blocks) through `python -m rvtreader.cli_main --jsonl`.
Checks: exit code in {0,2,3,4}, one parseable JSONL record, no traceback on stderr, finishes within the timeout. Aggregate output only.  rvt_fuzz.py LIST N SEED"""
import collections, json, os, random, subprocess, sys
lst, N, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
fs = [f for f in (l.strip() for l in open(lst)) if f]
rnd = random.Random(seed); W = '/tmp/claude-1000/rf.rvt'; c = collections.Counter(); ex = {}
env = dict(os.environ, RVT_NOCACHE='1')
for n in range(N):
    f = rnd.choice(fs); d = bytearray(open(f, 'rb').read()); m = rnd.choice(['flip', 'trunc', 'zero', 'head'])
    if m == 'flip':
        for _ in range(rnd.randint(1, 40)): d[rnd.randrange(len(d))] = rnd.randrange(256)
    elif m == 'trunc': d = d[:rnd.randrange(8, len(d))]
    elif m == 'zero':
        a = rnd.randrange(len(d)); d[a:a + rnd.randint(1, 8192)] = b'\0' * min(8192, len(d) - a)
    else:
        for i in range(0, min(len(d), 1024)):
            if rnd.random() < .05: d[i] = rnd.randrange(256)
    open(W, 'wb').write(d)
    try: r = subprocess.run([sys.executable, '-m', 'rvtreader.cli_main', '--jsonl', W], capture_output=True, text=True, timeout=300, env=env, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
    except subprocess.TimeoutExpired: c['HANG'] += 1; continue
    bad = []
    if r.returncode not in (0, 2, 3, 4): bad.append('exit%d' % r.returncode)
    try: json.loads(r.stdout.split('\n')[0]); st = json.loads(r.stdout.split('\n')[0]).get('status')
    except Exception: bad.append('unparseable'); st = None
    if 'Traceback' in r.stderr: bad.append('traceback')
    c[st] += 1
    for b in bad:
        c['BAD:' + b] += 1
        if b not in ex: ex[b] = (n, m, r.stderr[-300:].replace('\n', ' | '))
os.path.exists(W) and os.remove(W)
print(dict(c))
for k, v in ex.items(): print(k, v)
