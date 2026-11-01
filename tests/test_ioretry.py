"""savegate reads (load, fingerprint, backup source) wait out a transient sharing violation. Simulated PermissionError; any OS."""
import os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from savegate import ioretry as R, guard

class T(unittest.TestCase):
    def test_retry_then_ok(self):
        p = tempfile.mkstemp()[1]; self.addCleanup(os.remove, p); open(p, 'wb').write(b'xyz'); n = []; real = open
        def flaky(path, *a, **k):
            n.append(1)
            if len(n) < 4: raise PermissionError(13, 'in use')
            return real(path, *a, **k)
        with mock.patch('builtins.open', flaky), mock.patch('time.sleep'):
            self.assertEqual(R.read_bytes(p), b'xyz')
        self.assertEqual(len(n), 4)
    def test_gives_up(self):
        with mock.patch('builtins.open', side_effect=PermissionError(13, 'x')), mock.patch('time.sleep'):
            with self.assertRaises(PermissionError): R.sha256_retry('/x')
    def test_missing_not_retried(self):
        with self.assertRaises(FileNotFoundError): R.read_bytes('/nonexistent/zz')
    def test_guard_fingerprint(self):
        p = tempfile.mkstemp()[1]; self.addCleanup(os.remove, p); open(p, 'wb').write(b'q' * 10)
        fp = guard.fingerprint(p); self.assertEqual(fp.size, 10); guard.check_unchanged(p, fp)
if __name__ == '__main__': unittest.main()
