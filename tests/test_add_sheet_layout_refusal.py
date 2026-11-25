"""Sheet ADD with a template from ANOTHER file whose referenced ids have other classes in the base must exit with a clean 'REFUSED:'
message, no traceback, no output, original byte-identical (c4x-opusadds 2026-11-25: Snowdon Facades 2026 + the HVAC 2026 Revit sheet
witness raised a raw AssertionError). Local-only inputs; skips without them."""
import hashlib, os, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2026/58_Snowdon_Towers_Sample_Facades.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit26hvacsheet/sheet.rvt')
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_clean_refusal(self):
        h0 = hashlib.sha256(open(S, 'rb').read()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_sheet_gen.py'), S, TF, '1545680', o], capture_output=True, text=True, timeout=1800)
            self.assertIn('REFUSED:', r.stderr + r.stdout); self.assertNotIn('Traceback', r.stderr); self.assertFalse(os.path.exists(o))
        self.assertEqual(hashlib.sha256(open(S, 'rb').read()).hexdigest(), h0)
if __name__ == '__main__': unittest.main()
