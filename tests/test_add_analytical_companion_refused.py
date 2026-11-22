"""ADD clone of a pre-2023 structural column is refused: every column names its AnalyticalModelColumn companion in its header deletion list
(rst_basic 2020/2021/2022: 30/30 columns), and a lone copy would leave the new instance without its analytical model. Framing is NOT refused:
an AnalyticalModelBeam links back only via m_ownerElementId (empty dependents list), and Revit 2022 accepted a lone beam clone (VM PASS b9).
Pins existing behaviour (dependents screen); nothing may be written. Autodesk rst_basic 2022 sample."""
import os, sys, subprocess, tempfile, unittest
F = os.path.expanduser('~/rvt-research/corpus/2022/30_rst_basic_sample_project.rvt')
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_add_clone.py')

@unittest.skipUnless(os.path.exists(F), 'no corpus')
class AnalyticalCompanion(unittest.TestCase):
    def test_column_refused(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, F, out, '--src', '1046264'], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('AnalyticalModelColumn', r.stdout + r.stderr)
            self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])

if __name__ == '__main__': unittest.main()
