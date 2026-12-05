"""c1x-rvtread 264: ElemTable episode changed without a ContentDocuments change is refused; both changed or both equal pass; unknown parts are not judged."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from savegate.adapters import _et_episode, _et_episode_bad, _Rows
def tab(RW, ep):
    n = 3; W = 4 if RW == 28 else 8; b = bytearray(6) + bytes(RW * n); b[2:6] = n.to_bytes(4, 'little'); t = bytearray(19 if RW == 28 else 24)
    t[8:8 + (3 if RW == 28 else 4)] = ep.to_bytes(3 if RW == 28 else 4, 'little'); return bytes(b + t), n
def R(RW, ep, cd):
    a, n = tab(RW, ep); r = _Rows({1: b'', 2: b'', 3: b''}); r.episode = _et_episode(a, n, RW); r.cd = cd; return r
class T(unittest.TestCase):
    def test(self):
        for RW in (28, 40):
            x = R(RW, 2064, 'aa'); self.assertEqual(x.episode, 2064)
            self.assertEqual(_et_episode_bad(x, R(RW, 2064, 'aa')), [])
            self.assertEqual(_et_episode_bad(x, R(RW, 2305, 'bb')), [])
            self.assertEqual(len(_et_episode_bad(x, R(RW, 2305, 'aa'))), 1)
            self.assertEqual(_et_episode_bad(x, R(RW, 2305, None)), [])
if __name__ == '__main__': unittest.main()
