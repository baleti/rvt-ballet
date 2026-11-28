"""c3x-opusjudge 2026-11-28: tools/rvt_add_column_gen3.py copies Revit's companion symbol verbatim, whose geometry sits at the TEMPLATE column's
position. VM (strict 'place' twin, judge1 7616ba1): coladd24f at (10,10) from the template at (5,5) opened clean in Revit 2024 with the exact
Location, but Revit's bbox stayed at (5,5). An off-template position is now refused before anything is written. Revit-made witness files
(local, not committed); skipped without them."""
import os, subprocess, sys, tempfile, unittest
H = os.path.expanduser('~'); T = os.path.dirname(os.path.abspath(__file__)) + '/../tools/'; W = H + '/c6x-tmp/witness/'

@unittest.skipUnless(all(os.path.exists(W + n) for n in ('A.rvt', 'col.rvt')), 'no witness files')
class OffPos(unittest.TestCase):
    def test_refused(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, T + 'rvt_add_column_gen3.py', W + 'A.rvt', '606069', W + 'col.rvt', '1028040', '10', '10', out], capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'))
            self.assertNotEqual(r.returncode, 0); self.assertIn('differs from the template column', r.stdout + r.stderr); self.assertEqual(os.listdir(d), [])

if __name__ == '__main__': unittest.main()
