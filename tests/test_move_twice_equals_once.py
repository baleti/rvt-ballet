"""c4x-rvtdiff 349: two separate +0.5 ft moves of window 301610 equal one +1.0 ft move (0 differing byte runs); no drift across chained saves. Synthetic lab scene."""
import os, subprocess, sys, tempfile, unittest
S = os.path.expanduser('~/rvt-research/write-lab/scenes/2024_house3.rte'); E = os.path.expanduser('~/rvt-research/edit-lab/rvtedit.py')
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_diff.py')
@unittest.skipUnless(os.path.exists(S) and os.path.exists(E), 'lab files absent')
class X(unittest.TestCase):
    def test_twice_equals_once(self):
        d = tempfile.mkdtemp(); a, b, c = d + '/a.rte', d + '/b.rte', d + '/c.rte'
        for src, dst, op in ((S, a, 'mv:301610:0.5:0:0'), (a, b, 'mv:301610:0.5:0:0'), (S, c, 'mv:301610:1.0:0:0')):
            p = subprocess.run([sys.executable, E, src, dst, op], capture_output=True, text=True, cwd=os.path.dirname(E))
            self.assertTrue(os.path.exists(dst), p.stdout + p.stderr)
        r = subprocess.run([sys.executable, T, b, c, '--max', '5'], capture_output=True, text=True).stdout
        self.assertRegex(r, r'0 changed'); self.assertRegex(r, r'changed 0 ')
if __name__ == '__main__': unittest.main()
