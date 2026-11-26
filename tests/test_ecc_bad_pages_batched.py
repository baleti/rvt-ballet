"""_ecc_bad_pages (batched) returns exactly what the one-shot reference returns, incl. injected page damage, and its tracemalloc peak is lower (check_many on all pages at once peaked ~10 x the stream). Synthetic 2024 .rte, local; skips without it."""
import os, sys, tracemalloc
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
from rvtballet.edit import WL
sys.path.insert(0, WL)
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
try: import cfb, rvtw, ecc
except ImportError: print('skip'); sys.exit(0)
if not os.path.exists(S): print('skip'); sys.exit(0)
def ref(d, rvtw):
    if d[:5] == b'<?xml' or d[:2] == b'\x1f\x8b': return []
    full = len(d) // rvtw.PAGE_STORED
    pg = [d[i * rvtw.PAGE_STORED:(i + 1) * rvtw.PAGE_STORED] for i in range(full)]
    ok = ecc.check_many(pg) if pg else []
    bad = [i for i in range(full) if not ok[i]]; last = d[full * rvtw.PAGE_STORED:]
    if last and (ecc.params(len(last)) is None or not ecc.check(last)): bad.append(full)
    return bad
st = cfb.CFB(open(S, 'rb').read()).streams(); k = max((k for k in st if k.startswith('Partitions/')), key=lambda k: len(st[k].data)); d = bytes(st[k].data)
npg = len(d) // rvtw.PAGE_STORED; print(k, len(d) >> 10, 'KB', npg, 'pages')
assert save._ecc_bad_pages(d, rvtw) == ref(d, rvtw) == [], 'clean stream must report none'
b = bytearray(d)
for pgi in (0, 1, npg // 2, npg - 1): b[pgi * rvtw.PAGE_STORED + 100] ^= 0x10
b = bytes(b); r = ref(b, rvtw); n = save._ecc_bad_pages(b, rvtw); assert n == r and len(r) >= 3, (n, r); print('damaged pages equal', r)
pk = {}
for name, f in (('ref', ref), ('new', save._ecc_bad_pages)):
    tracemalloc.start(); f(d, rvtw); pk[name] = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
print('peak KB ref', pk['ref'] >> 10, 'new', pk['new'] >> 10); assert pk['new'] < 0.7 * pk['ref'], pk
print('ok')
