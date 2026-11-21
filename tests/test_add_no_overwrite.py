"""ADD generators must not overwrite an existing output file (level gen: sample Structural 2024, local only; refusal happens before any build output). Skipped when the sample is absent."""
import os, subprocess, sys, tempfile, unittest
TOOL = os.path.join(os.path.dirname(__file__), '..', 'tools', 'rvt_add_level_gen.py')
F = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
class T(unittest.TestCase):
    def test_existing_output_kept(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); open(out, 'w').write('keep')
            r = subprocess.run([sys.executable, TOOL, F, out, 'LvTest', '55.0'], capture_output=True, text=True, timeout=1800)
            self.assertNotEqual(r.returncode, 0); self.assertIn('already exists', r.stderr + r.stdout)
            self.assertEqual(open(out).read(), 'keep')
if __name__ == '__main__': unittest.main()
