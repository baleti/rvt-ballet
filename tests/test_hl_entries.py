"""c3x-rvtread 388: header-list entry rule helper: changed/added/removed entries outside the declared set are reported."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.adapters import _hl_bad
class T(unittest.TestCase):
    def test(self):
        a = {1: b'x' * 120, 2: b'y' * 130, 3: b'z' * 110}
        self.assertEqual(_hl_bad(a, dict(a), set()), [])
        b = dict(a); b[2] = b'y' * 129 + b'Q'
        self.assertEqual(_hl_bad(a, b, set()), [2]); self.assertEqual(_hl_bad(a, b, {2}), [])
        c = dict(a); del c[3]; self.assertEqual(_hl_bad(a, c, set()), [3]); self.assertEqual(_hl_bad(a, c, {3}), [])
        d = dict(a); d[9] = b'n' * 100; self.assertEqual(_hl_bad(a, d, {1}), [9])
if __name__ == '__main__': unittest.main()
