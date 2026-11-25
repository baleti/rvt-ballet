"""c6x-opusfams 2026-11-25: tools/famload/rebase.py hunk walk must resync across ONE insertion larger than its 64 KB look window
(Revit 2021 load family inserts ~910 KB of unit JSON into Global/ContentDocuments; the walk raised 'resync lost' and the load .rfa
build refused). Synthetic data only: repetitive padding right after the insertion point (as in the Revit stream), a unique tail.
Also checks that the far resync refuses when the anchor is ambiguous (no fake resync on repeated bytes)."""
import os, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'famload'))
import rebase as R
rnd = random.Random(7)
def blob(n): return bytes(rnd.getrandbits(8) for _ in range(n))
head = blob(5000); pad = (b'\x02\x00\x00\x00' + b'\xff' * 4) * 64; tail = blob(300000); ins = blob(200000)
a = head + pad + tail; b = head + ins + pad + tail
h = R._hunks(a, b)
out, rep = R.apply(a, [x[:5] for x in h], 0, -1, 0, 8)
assert out == b, 'rebased stream differs from the target'
assert len(ins) <= sum(len(x[2]) for x in h) <= len(ins) + len(pad), 'hunk set is not the insertion (+ at most the padding it re-states): %d bytes' % sum(len(x[2]) for x in h)
# ambiguous: the bytes after the insertion repeat elsewhere -> the fallback must not pick one (refuse instead of guessing)
rep2 = blob(40000); a2 = head + rep2 + blob(10) + rep2; b2 = head + blob(150000) + rep2 + blob(10) + rep2
assert R._far_resync(a2, b2, len(head), len(head), 24) is None, 'far resync accepted an ambiguous anchor'
print('ok')
