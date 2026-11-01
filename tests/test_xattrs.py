"""xattr copy: real on Linux where the file system allows user.* attributes; the macOS libc path is exercised through the injected-implementation hook (no Mac here)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from savegate import xattrs as X, atomic as A

class T(unittest.TestCase):
    def test_injected(self):
        store = {'a': {'com.apple.metadata:_kMDItemUserTags': b'bplist00', 'com.apple.quarantine': b'0083;x'}, 'b': {}}
        n = X.copy_xattrs('a', 'b', _impl=(lambda p: list(store[p]), lambda p, k: store[p][k], lambda p, k, v: store[p].__setitem__(k, v)))
        self.assertEqual(n, 2); self.assertEqual(store['b'], store['a'])
    def test_failures_swallowed(self):
        def bad(p, k, v): raise OSError(1, 'denied')
        self.assertEqual(X.copy_xattrs('a', 'b', _impl=(lambda p: ['k'], lambda p, k: b'v', bad)), 0)
        def boom(p): raise OSError(2, 'x')
        self.assertEqual(X.copy_xattrs('a', 'b', _impl=(boom, None, None)), 0)
    @unittest.skipUnless(hasattr(os, 'setxattr'), 'no os.setxattr')
    def test_real_roundtrip_through_commit(self):
        d = tempfile.mkdtemp(); p = d + '/a.dwg'; open(p, 'wb').write(b'old')
        try: os.setxattr(p, 'user.tag', b'red')
        except OSError: self.skipTest('file system without user xattrs')
        t = A.write_temp(p, b'new'); A.commit_temp(t, p, copy_mode_from=p)
        self.assertEqual(open(p, 'rb').read(), b'new'); self.assertEqual(os.getxattr(p, 'user.tag'), b'red')
if __name__ == '__main__': unittest.main()
