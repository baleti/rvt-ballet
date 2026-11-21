"""elemtable_refs on synthetic 28 B and 40 B ElemTables: references (not -1) are returned, -1 rows skipped, odd layout gives None."""
import os, sys, struct, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvtreadcov
def table(RW, rows):
    W = 4 if RW == 28 else 8; off = 24 if RW == 28 else 28; tail = 19 if RW == 28 else 24
    b = bytearray(6); struct.pack_into('<I', b, 2, len(rows))
    for i, t in rows:
        r = bytearray(RW); r[:W] = i.to_bytes(W, 'little'); r[off:off + 4] = (t & 0xffffffff).to_bytes(4, 'little'); b += r
    return bytes(b) + bytes(tail)
class Refs(unittest.TestCase):
    def test_both_layouts(self):
        for RW in (28, 40):
            a = table(RW, [(10, -1), (11, 10), (12, 10), (13, -1)])
            self.assertEqual(rvtreadcov.elemtable_refs(a), {11: 10, 12: 10})
    def test_bad(self):
        self.assertIsNone(rvtreadcov.elemtable_refs(b'\0' * 5))
        self.assertIsNone(rvtreadcov.elemtable_refs(table(28, [(1, -1)]) + bytes(100)))
PAD = [(100 + k, -1) for k in range(8)]    # layout detection needs 12*n > 64 to tell 28 B from 40 B rows apart (real tables have thousands of rows)
class Dangling(unittest.TestCase):
    def test_delta(self):
        for RW in (28, 40):
            self.assertEqual(rvtreadcov.elemtable_dangling(table(RW, PAD + [(10, -1), (11, 10)])), set())
            self.assertEqual(rvtreadcov.elemtable_dangling(table(RW, PAD + [(11, 10), (12, 11)])), {(11, 10)})
if __name__ == '__main__': unittest.main()
