"""Text ADD template with no text fragments (c4x-opusadds 2026-11-24): vendor Snowdon TextNotes (2025 HVAC, every 2026 file checked) keep their
text only in the RTF stream (TextElement.m_arrTextFragments count 0). tools/rvt_add_text_gen.py clones the single-fragment layout of the
Revit-saved 2024/2025 templates and used to stop with a raw AssertionError on such a template. It must be a clean REFUSED: no output, no temp
file, original byte-identical. Local-only Autodesk sample; skipped when absent."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_text_gen.py')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S), 'no Snowdon HVAC 2025 sample')
class T(unittest.TestCase):
    def test_rtf_only_template_refused_clean(self):
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, S, S, '1421361', '2.7', '3.1', 'C4X 25', out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
