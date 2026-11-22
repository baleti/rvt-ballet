"""ADD generators refuse a Revit year they were not judge-verified on (c6x item 83): column ADD is 2024 only (Revit 2025 silently drops it), grid/text/sheet/level 2024 and 2025. Clean REFUSED, nonzero exit, no output, no traceback."""
import os, subprocess, sys, tempfile, unittest
T = os.path.join(os.path.dirname(__file__), '..', 'tools')
S25 = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
class G(unittest.TestCase):
    def _refused(self, tool, args):
        if not os.path.exists(S25): self.skipTest('sample not present')
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(T, tool)] + [a.replace('OUT', out) for a in args], capture_output=True, text=True, timeout=600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('only judge-verified for Revit 2024 (this base is 2025)', r.stderr + r.stdout)
            self.assertNotIn('Traceback', r.stderr); self.assertFalse(os.path.exists(out))
    def test_column_gen3_2025(self): self._refused('rvt_add_column_gen3.py', [S25, '1', S25, '1', '0', '0', 'OUT'])
    def test_column_gen2_2025(self): self._refused('rvt_add_column_gen2.py', [S25, '1', S25, '1', '0', '0', 'OUT'])
    def test_column_gen_2025(self): self._refused('rvt_add_column_gen.py', [S25, '1', '0', '0', 'OUT'])
if __name__ == '__main__': unittest.main()
