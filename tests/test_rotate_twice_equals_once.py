"""c4x-rvtdiff 352: column rotate +30 then +30 (two saves) vs +60 (one save). The stored bbox is derived from the current geometry, so a chain may differ from a single step only in that element's header/bbox; pinned: no second element, no record change, no add/remove."""
import os as _o; _o.environ.setdefault('RVTBALLET_ROTATE_ANY_ANGLE', '1')      # 284a: this test exercises writer/gate mechanics, not the instance-bbox angle guard
import os, re, shutil, subprocess, sys, tempfile, unittest
S = os.path.expanduser('~/c2x-cols2.rvt'); E = os.path.expanduser('~/rvt-research/edit-lab/rvtedit.py')
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_diff.py')
@unittest.skipUnless(os.path.exists(S) and os.path.exists(E), 'lab files absent')
class X(unittest.TestCase):
    def test_twice_vs_once(self):
        d = tempfile.mkdtemp(); o, a, b, c = (d + '/' + n for n in ('o.rte', 'a.rte', 'b.rte', 'c.rte'))
        shutil.copy(S, o)
        for src, dst, op in ((o, a, 'rot:301592:30'), (a, b, 'rot:301592:30'), (o, c, 'rot:301592:60')):
            p = subprocess.run([sys.executable, E, src, dst, op], capture_output=True, text=True, cwd=os.path.dirname(E)); self.assertTrue(os.path.exists(dst), p.stderr[-300:])
        r = subprocess.run([sys.executable, T, b, c, '--max', '5'], capture_output=True, text=True).stdout
        print(r[:600])
        self.assertIn('added 0 []  removed 0 []', r)
        m = re.search(r'changed (\d+) ', r); self.assertLessEqual(int(m.group(1)), 1)
        if int(m.group(1)): self.assertIn('id 301592 hdr_changed=', r); self.assertIn('reclen [[], []]', r)
if __name__ == '__main__': unittest.main()
