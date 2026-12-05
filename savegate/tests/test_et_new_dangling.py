"""c1x-rvtread 243: new dangling ElemTable references (delete of a referenced id, or a new row pointing at nothing) are found; pre-existing ones are not."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.adapters import _et_new_dangling
def row(i, ref, RW):
    r = bytearray(RW); W = 4 if RW == 28 else 8; r[:W] = i.to_bytes(W, 'little'); off = 24 if RW == 28 else 28
    r[off:off + 4] = (ref & 0xffffffff).to_bytes(4, 'little'); return bytes(r)
class T(unittest.TestCase):
    def test_both(self):
        for RW in (28, 40):
            a = {i: row(i, r, RW) for i, r in [(1, -1), (2, 1), (3, 99)]}      # 3 -> 99 already dangling in the source
            b = dict(a); del b[1]                                            # delete the target of 2
            self.assertEqual(_et_new_dangling(a, b), {(2, 1)})
            self.assertEqual(_et_new_dangling(a, a), set())
            c = dict(a); c[4] = row(4, 77, RW)
            self.assertEqual(_et_new_dangling(a, c), {(4, 77)})
if __name__ == '__main__': unittest.main()
