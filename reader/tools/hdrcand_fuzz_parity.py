"""hdrcand_fuzz_parity.py SAMPLE [N] [SEED]: rvt_core.header_candidates vs rvt_scan.header_candidates (Python/numpy reference) on a 4 MB window of a decoded partition with N random damages (flip/zero/insert/truncate) and random id sets (real ids, plus random extra ids). Same list required."""
import sys, os, random, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, rvt_core, rvt_scan as S, rvt2text as T
o, cls, ids = S.load(sys.argv[1]); W = S.id_size(cls); N = int(sys.argv[2]) if len(sys.argv) > 2 else 200; rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
pn = sorted('/'.join(e) for e in o.listdir(streams=True) if '/'.join(e).startswith('Partitions/'))[0]
ch = T.joined(o.openstream(pn).read()); ids = sorted(ids); c = collections.Counter()
for n in range(N):
    s = rnd.randrange(0, max(1, len(ch) - 4_000_000)); d = bytearray(ch[s:s + 4_000_000])
    m = rnd.choice(['flip', 'zero', 'ins', 'trunc', 'tiny'])
    if m == 'flip':
        for _ in range(rnd.randint(1, 200)): d[rnd.randrange(len(d))] = rnd.randrange(256)
    elif m == 'zero': a = rnd.randrange(len(d)); d[a:a + 65536] = b'\0' * len(d[a:a + 65536])
    elif m == 'ins': a = rnd.randrange(len(d)); d[a:a] = bytes(rnd.randrange(256) for _ in range(rnd.randint(1, 7)))
    elif m == 'trunc': d = d[:rnd.randrange(0, len(d))]
    else: d = d[:rnd.randrange(0, 40)]
    d = bytes(d); sel = sorted(set(rnd.sample(ids, min(len(ids), rnd.randint(1, len(ids)))) + [rnd.randrange(1 << 20) for _ in range(rnd.randint(0, 50))]))
    a = list(rvt_core.header_candidates(d, sel, W)); p = [int(x) for x in S.header_candidates(d, np.array(sel, dtype=np.uint32 if W == 4 else np.uint64), W)]
    c[(m, 'same' if a == p else 'DIFF')] += 1
    if a != p: print('DIFF', m, n, len(a), len(p), a[:3], p[:3])
print(dict(c))
