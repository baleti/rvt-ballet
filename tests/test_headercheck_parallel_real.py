"""c1x-rvtmatrix: header reads of two DIFFERENT real .rte scenes in parallel threads (what two simultaneous saves of different models do in the server) must equal their sequential results, every round. fastquery keeps fd/path/stat in a process-global; before the lock in headercheck this raced (spurious FileChanged or a read of the other file). Synthetic write-lab scenes only."""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
D = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/')
A, B = D + '2024_writer_cols2.rte', D + '2024_writer_hosted2.rte'
if not (os.path.exists(A) and os.path.exists(B)): print('skip'); sys.exit(0)
from rvtballet import headercheck
bufA, bufB = open(A, 'rb').read(), open(B, 'rb').read()
jobs = {'A': (bufA, [301595]), 'B': (bufB, [281147])}
ref = {k: {e: tuple(map(str, v)) for e, v in headercheck._headers(*jobs[k]).items()} for k in jobs}
assert ref['A'] and ref['B'] and ref['A'] != ref['B'], ref
bad = []
def run(k, out):
    try: out[k] = {e: tuple(map(str, v)) for e, v in headercheck._headers(*jobs[k]).items()}
    except Exception as ex: out[k] = repr(ex)
for rnd in range(6):
    out = {}; ts = [threading.Thread(target=run, args=(k, out)) for k in jobs]
    [t.start() for t in ts]; [t.join() for t in ts]
    for k in jobs:
        if out[k] != ref[k]: bad.append((rnd, k, str(out[k])[:120]))
assert not bad, bad
print('parallel header reads of two real scenes equal the sequential ones (6 rounds) OK')
