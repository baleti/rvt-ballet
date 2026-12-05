"""A temp file that silently ends up shorter/different on disk (lying disk, no error raised) must be caught by the
read-back before any replace: DiskError, original byte-identical, no temp left. Simulated, any OS."""
import os, sys, tempfile, shutil, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from savegate import atomic as A, core as C

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, True)
        self.p = self.d + '/a.bin'; open(self.p, 'wb').write(b'ORIGINAL' * 5000)
    def _case(self, damage):
        new = bytes(range(256)) * 400
        real = A.write_temp
        def lying(dest, data): return real(dest, damage(data))
        with mock.patch.object(A, 'write_temp', lying):
            with self.assertRaises(Exception) as cm:
                C._produce(None, new, {}, self.p, False)
        self.assertIn('read-back', str(cm.exception))
        self.assertEqual(open(self.p, 'rb').read(), b'ORIGINAL' * 5000)
        self.assertEqual([x for x in os.listdir(self.d) if x != 'a.bin'], [])
    def test_half_written(self): self._case(lambda b: b[:len(b) // 2])
    def test_one_byte_short(self): self._case(lambda b: b[:-1])
    def test_zero_length(self): self._case(lambda b: b'')
    def test_one_byte_flipped(self): self._case(lambda b: b[:100] + bytes([b[100] ^ 1]) + b[101:])
    def test_padded(self): self._case(lambda b: b + b'\0')
if __name__ == '__main__': unittest.main()
