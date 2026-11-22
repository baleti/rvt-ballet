"""c1x-rvtadd item 171: changed_headers must REFUSE header changes other than 'one id inserted + one count +1'. Synthetic headers, no files."""
import sys, os, struct, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import hdrdiff_helper as H
def hdr(i, body):
    return struct.pack('<Q', i) + struct.pack('<I', len(body)) + body
def run(a, b, fid=77):
    H.hdrs = lambda p: a if p == 'a' else b
    return H.changed_headers('a', 'b', 55, fid)
class T(unittest.TestCase):
    def test_ok(self):
        x = struct.pack('<I', 2) + struct.pack('<2Q', 10, 20) + b'tail'
        y = struct.pack('<I', 3) + struct.pack('<3Q', 10, 20, 55) + b'tail'
        r = run({1: hdr(1, x)}, {1: hdr(1, y)})
        self.assertEqual(r[1], hdr(1, struct.pack('<I', 3) + struct.pack('<3Q', 10, 20, 77) + b'tail'))
    def test_ignore_unrelated_header_diff(self):
        self.assertEqual(run({1: hdr(1, b"abcd")}, {1: hdr(1, b"abce")}), {})
    def test_refuse_other_change(self):
        x = struct.pack('<I', 2) + struct.pack('<2Q', 10, 20)
        y = struct.pack('<I', 3) + struct.pack('<3Q', 10, 21, 55)
        with self.assertRaises(AssertionError): run({1: hdr(1, x)}, {1: hdr(1, y)})
    def test_refuse_no_count(self):
        x = struct.pack('<I', 2) + struct.pack('<2Q', 10, 20)
        y = struct.pack('<I', 2) + struct.pack('<3Q', 10, 20, 55)
        with self.assertRaises(AssertionError): run({1: hdr(1, x)}, {1: hdr(1, y)})
if __name__ == '__main__': unittest.main()
