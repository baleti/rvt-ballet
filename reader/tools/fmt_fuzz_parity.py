"""fmt_fuzz_parity.py SAMPLE [N] [SEED]: fmt_parser._parse_raw native (rvt_core.parse_formats) vs the Python reference loop (RVT_NO_NATIVE_FMT) on N damaged copies of the decompressed Formats/Latest stream (byte flips, zeroing, truncation, insertion). Same result or same exception type required."""
import sys, os, random, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import olefile, fmt_parser as fp
from rvtfmt import inflate_stream
o = olefile.OleFileIO(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 2000; rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
b = bytes(inflate_stream(o.openstream('Formats/Latest').read())[1]); c = collections.Counter()
def norm(x):
    # key order is not part of the contract: compare structure (dicts sorted by key), repr of leaves
    if isinstance(x, dict): return tuple(sorted((str(k), norm(v)) for k, v in x.items()))
    if isinstance(x, (list, tuple)): return tuple(norm(v) for v in x)
    return repr(x)
def run(d, nat):
    if nat: os.environ.pop('RVT_NO_NATIVE_FMT', None)
    else: os.environ['RVT_NO_NATIVE_FMT'] = '1'
    try: return ('ok', norm(fp._parse_raw(d)))
    except BaseException as e: return ('exc', type(e).__name__)
assert fp._native_fmt is not None, 'no native'
for n in range(N):
    d = bytearray(b); m = rnd.choice(['flip', 'zero', 'trunc', 'ins'])
    if m == 'flip':
        for _ in range(rnd.randint(1, 8)): d[rnd.randrange(len(d))] = rnd.randrange(256)
    elif m == 'zero': s = rnd.randrange(len(d)); d[s:s + rnd.choice([1, 4, 64])] = bytes(rnd.choice([1, 4, 64]))[:len(d) - s] if False else b'\0' * min(len(d) - s, rnd.choice([1, 4, 64]))
    elif m == 'trunc': d = d[:rnd.randrange(0, len(d))]
    else: s = rnd.randrange(len(d)); d[s:s] = bytes(rnd.randrange(256) for _ in range(rnd.randint(1, 8)))
    d = bytes(d); a, p = run(d, True), run(d, False)
    k = 'same' if a == p else 'DIFF'; c[(m, k)] += 1
    if a != p: print('DIFF', m, n, a[0], str(a[1])[:80], '|', p[0], str(p[1])[:80])
print(dict(c))
