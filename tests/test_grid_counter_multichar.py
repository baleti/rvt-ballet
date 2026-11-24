"""Latest grid-name counter (tools/rvt_level_latest_patch.patch_grid, 4-byte ids): the counter is a u32 length + UTF-16 string followed by
[byte] 7a e1 ff. Revit 2021 rme_basic witness: '10' -> '11' (2 chars), reproduced byte for byte on Revit's own Latest (c4x-opusadds).
Synthetic Latest bytes only: the 2-char counter is patched in place; a length-changing successor ('9' -> '10', not witnessed) and an
ambiguous counter are refused; the legacy 1-char letter counter is unchanged."""
import os, struct, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_level_latest_patch as P
LV = [100, 101]; GR = [200, 201, 202]
def latest(counter, extra=b''):
    u = lambda *v: b''.join(struct.pack('<I', x) for x in v)
    return (b'\xee' * 16 + u(len(GR), *GR) + b'\xee' * 16 + b'\x01\x00\x00\x00' + u(3, *LV, 102) + b'\xee' * 16
            + u(len(counter)) + counter.encode('utf-16-le') + b'\xb8\x7a\xe1\xff' + extra + b'\xee' * 16)
class T(unittest.TestCase):
    def setUp(self): P.set_width(4)
    def tearDown(self): P.set_width(8)
    def test_two_char_counter(self):
        out, ops = P.patch_grid(latest('10'), LV, GR, 300, '11', grid_names=['1', '10', 'A'])
        self.assertIn('11'.encode('utf-16-le') + b'\xb8\x7a\xe1\xff', out)
        self.assertNotIn('10'.encode('utf-16-le') + b'\xb8\x7a\xe1\xff', out)
        self.assertEqual(len(out), len(latest('10')) + 8)      # two 4-byte id insertions, counter same length
    def test_length_change_refused(self):
        with self.assertRaises(AssertionError): P.patch_grid(latest('9'), LV, GR, 300, '10', grid_names=['8', '9'])
    def test_ambiguous_refused(self):
        dup = struct.pack('<I', 2) + '10'.encode('utf-16-le') + b'\xb8\x7a\xe1\xff'
        with self.assertRaises(AssertionError): P.patch_grid(latest('10', extra=b'\xee' * 8 + dup), LV, GR, 300, '11', grid_names=['10'])
    def test_one_char_letter_unchanged(self):
        out, ops = P.patch_grid(latest('C'), LV, GR, 300, 'D', grid_names=['A', 'B', 'C'])
        self.assertIn(b'\x01\x00\x00\x00D\x00\xb8\x7a\xe1\xff', out)
if __name__ == '__main__': unittest.main()
