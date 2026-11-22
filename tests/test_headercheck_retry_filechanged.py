"""c1x-rvtmatrix: header comparison on a private temp copy retries ONCE when the reader reports FileChanged (seen as 422 output_unreadable under load); a second failure must still raise. Synthetic stub, no Revit file."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import headercheck, fastquery
real = fastquery.classes
def stub(n_fail):
    calls = []
    def f(path, want, header_ids=None, **k):
        calls.append(path)
        assert open(path, 'rb').read() == b'abc'
        if len(calls) <= n_fail: raise fastquery.FileChanged(path, 'size/modification time of the open file changed')
        return ({}, {'ok': 1})
    return f, calls
try:
    f, calls = stub(1); fastquery.classes = f
    assert headercheck._headers(b'abc', [1]) == {'ok': 1}
    assert len(calls) == 2
    f, calls = stub(2); fastquery.classes = f
    try: headercheck._headers(b'abc', [1]); raise SystemExit('second failure must raise')
    except fastquery.FileChanged: pass
    assert len(calls) == 2
finally: fastquery.classes = real
print('headercheck retry OK')
# part 2: two threads reading different private copies must never overlap inside fastquery (its _G is process-global)
import threading, time
state = {'in': 0, 'max': 0}
def slow(path, want, header_ids=None, **k):
    state['in'] += 1; state['max'] = max(state['max'], state['in']); time.sleep(0.2); state['in'] -= 1; return ({}, {'ok': 1})
fastquery.classes = slow
try:
    ts = [threading.Thread(target=headercheck._headers, args=(b'abc', [1])) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
finally: fastquery.classes = real
assert state['max'] == 1, 'concurrent fastquery reads overlapped: %d' % state['max']
print('headercheck serialised OK')
