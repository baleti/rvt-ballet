"""c1x-rvtread 258: ElemTable id counter rules: counter < max id refused, counter lowered vs source refused, equal/raised fine, unknown tail ignored."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.adapters import _et_counter, _et_counter_bad, _Rows
def table(RW, ids, counter, tail_ok=True):
    W = 4 if RW == 28 else 8; b = bytearray(6) ; b[2:6] = len(ids).to_bytes(4, 'little')
    for i in ids: r = bytearray(RW); r[:W] = i.to_bytes(W, 'little'); b += r
    t = bytearray(19 if RW == 28 else 24); o = 11 if RW == 28 else 12; t[o:o + W] = counter.to_bytes(W, 'little')
    return bytes(b + (t if tail_ok else t[:-1])), len(ids)
def rows(RW, ids, counter, **k):
    a, n = table(RW, ids, counter, **k); R = _Rows({i: b'' for i in ids}); R.counter = _et_counter(a, n, RW, 4 if RW == 28 else 8); return R
class T(unittest.TestCase):
    def test_both(self):
        for RW in (28, 40):
            ok = rows(RW, [5, 9, 20], 20)
            self.assertEqual(ok.counter, 20)
            self.assertEqual(_et_counter_bad(ok, rows(RW, [5, 9, 20, 21], 21)), [])
            self.assertEqual(_et_counter_bad(ok, rows(RW, [5, 9, 20], 25)), [])
            self.assertEqual(len(_et_counter_bad(ok, rows(RW, [5, 9, 20, 21], 20))), 1)        # counter below max id
            self.assertEqual(len(_et_counter_bad(rows(RW, [5, 20], 30), rows(RW, [5, 20], 25))), 1)   # lowered
            self.assertEqual(_et_counter_bad(ok, rows(RW, [5, 9, 20], 1, tail_ok=False)), [])   # unknown tail: not judged
if __name__ == '__main__': unittest.main()
