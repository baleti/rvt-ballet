"""Disk full (ENOSPC) while writing the temp file or the backup: original byte-identical, no temp left. Simulated errors, any OS."""
import os, sys, errno, tempfile, shutil, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from savegate import atomic as A, backup as B

class T(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d, True); self.p = self.d + '/a.dwg'; open(self.p, 'wb').write(b'ORIGINAL' * 5000)
    def left(self): return [x for x in os.listdir(self.d) if x != 'a.dwg']
    def test_temp_write(self):
        with mock.patch.object(A, 'full_fsync', side_effect=OSError(errno.ENOSPC, 'No space left on device')):
            with self.assertRaises(OSError): A.write_temp(self.p, b'N' * 100000)
        self.assertEqual(open(self.p, 'rb').read(), b'ORIGINAL' * 5000); self.assertEqual(self.left(), [])
    def test_temp_write_short(self):
        real = os.fdopen
        class F:
            def __init__(s, f): s.f = f
            def __enter__(s): return s
            def __exit__(s, *a): s.f.close()
            def write(s, b): raise OSError(errno.ENOSPC, 'No space left on device')
        with mock.patch('os.fdopen', lambda fd, m: F(real(fd, m))):
            with self.assertRaises(OSError): A.write_temp(self.p, b'N' * 100000)
        self.assertEqual(self.left(), [])
    def test_backup_full(self):
        bd = self.d + '/bk'
        with mock.patch.object(B, 'backup_dirs', lambda p: [bd]), mock.patch.object(B, 'full_fsync', side_effect=OSError(errno.ENOSPC, 'No space left on device')):
            with self.assertRaises(B.DiskError): B.make_backup(self.p)
        self.assertEqual(open(self.p, 'rb').read(), b'ORIGINAL' * 5000); self.assertEqual(os.listdir(bd), [])
if __name__ == '__main__': unittest.main()
