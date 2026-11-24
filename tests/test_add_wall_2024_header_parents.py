"""c4x-rvtdiff 360: add-wall on a Revit-saved 2024 Structural base must write a header whose parent lists name only elements of THIS file (the template project's level 355 / GStyle 31 were copied before, Revit drops such a wall). Needs RVT_TEST_BASE = Revit-saved 2024 Structural (e.g. rvt_diff_vm no-op SaveAs base); skipped otherwise. Fails without RVT_HDRPAR_2024 derivation in edit-lab rvtedit.add_wall."""
import os, sys, subprocess, tempfile, unittest
B = os.environ.get('RVT_TEST_BASE')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_aw_auto.py')
@unittest.skipUnless(B and os.path.exists(os.path.expanduser(B)), 'set RVT_TEST_BASE to a Revit-saved 2024 Structural .rvt')
class X(unittest.TestCase):
    def test_parents_exist(self):
        B_ = os.path.expanduser(B)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, B_, o, '0', '0', '10', '0', '10', '2024'], capture_output=True, text=True, env=dict(os.environ, RVTGEN_INPLACE='1', RVT_HDRPAR_2024='1'))
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-400:])
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
            import rvt_parents_check as P
            new, bad = P.check(B_, o)
            self.assertEqual(len(new), 1); self.assertEqual(bad, [])
if __name__ == '__main__': unittest.main()
