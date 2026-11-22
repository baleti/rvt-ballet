"""rvt_add_level_gen on a file whose Latest level registries do not match the known layout (Site 2024, original unsaved Structural 2025) must print REFUSED, exit nonzero and leave no output (no traceback). Local-only corpus sample; skipped when absent."""
import os, subprocess, sys, tempfile, unittest
TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_level_gen.py')
F = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
class T(unittest.TestCase):
    def test_refused_clean_2025(self): self._run(os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt'))
    def test_refused_clean_site(self): self._run(os.path.expanduser('~/rvt-research/corpus/2024/47_Snowdon_Towers_Sample_Site.rvt'))
    def _run(self, F):
        if not os.path.exists(F): self.skipTest('sample not present')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, F, out, 'LvTest', '55.0'], capture_output=True, text=True, timeout=1800)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('REFUSED', r.stderr + r.stdout)
            self.assertNotIn('Traceback', r.stderr)
            self.assertFalse(os.path.exists(out))
if __name__ == '__main__': unittest.main()
