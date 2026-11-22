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
