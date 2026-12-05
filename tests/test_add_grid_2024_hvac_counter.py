"""Grid ADD on Snowdon HVAC 2024 with numeric grid names (item 257): the 0xb8 counter fallback is open for 2024; the grid is named '10' like
Revit's own add (Revit pair nf257). VM judge1 PASS 2026-12-05 (opens clean, Name 10 and presence exact, only the new id differs, 10154 elements).
Builds from the Revit pair and must equal the judged build byte for byte when on disk. Local-only inputs; skips without them."""
import hashlib, os, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
D = os.path.expanduser('~/c2x-diff/nf257'); B, A = os.path.join(D, 'base.rvt'), os.path.join(D, 'after.rvt')
REF = os.path.expanduser('~/c3x-tmp/rvtadd/g257/g.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(B) and os.path.exists(A), 'local inputs missing')
class T(unittest.TestCase):
    def test_grid_10_2024(self):
        h0 = h(B)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_grid_gen.py'), B, A, '1542984', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-400:] + r.stderr[-400:])
            self.assertIn('name 10', r.stdout)
            if os.path.exists(REF): self.assertEqual(h(o), h(REF))
        self.assertEqual(h(B), h0)
if __name__ == '__main__': unittest.main()
