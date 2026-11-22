"""rvt_add_floor_gen must REFUSE (clean message, nonzero exit, no output) when the template is not a Revit-made floor pair of the base: template == base (0 extra elements) or a template from another project. Local-only corpus samples; skipped when absent."""
import os, subprocess, sys, tempfile, unittest
TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_floor_gen.py')
H = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
S = os.path.expanduser('~/rvt-research/corpus/2024/47_Snowdon_Towers_Sample_Site.rvt')
class T(unittest.TestCase):
    def test_template_is_base(self): self._run(H, H)
    def test_template_other_project(self): self._run(H, S)
    def _run(self, base, tpl):
        if not (os.path.exists(base) and os.path.exists(tpl)): self.skipTest('sample not present')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, base, tpl, out, '0', '0', '10', '10'], capture_output=True, text=True, timeout=1800)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stderr + r.stdout)
            self.assertNotIn('Traceback', r.stderr); self.assertFalse(os.path.exists(out))
if __name__ == '__main__': unittest.main()
