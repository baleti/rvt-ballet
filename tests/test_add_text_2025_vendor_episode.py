"""Text ADD on vendor (multi-partition) Snowdon 2025 (c4x-opusadds 2026-11-25, VM b72 ESCAPE): with the global ElemTable pick the new note
lands in a partition whose newest creation episode is older (HVAC /23: pick 1101 vs 1099; Structural /22: 1059 vs 1056; Plumbing /16:
1211 vs 1207). Revit 2025 opened all three clean and SILENTLY DROPPED the note, while vcheck only warned. The tool must REFUSE (clean
message, no output, original byte-identical) until a VM-proven row rule replaces the refusal. Local-only inputs; skips without them."""
import hashlib, os, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit25hvactext/text.rvt')
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_refused(self):
        h0 = hashlib.sha256(open(S, 'rb').read()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_text_gen.py'), S, TF, '1544397', '2', '2', 'C4X TEST', o], capture_output=True, text=True, timeout=1800)
            self.assertIn('REFUSED:', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr); self.assertFalse(os.path.exists(o))
        self.assertEqual(hashlib.sha256(open(S, 'rb').read()).hexdigest(), h0)
if __name__ == '__main__': unittest.main()
