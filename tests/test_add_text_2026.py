"""Text ADD on vendor Snowdon HVAC 2026 (c4x-opusadds 2026-11-24). The template is Revit 2026's own TextNote (witness wit26hvactext: Revit added
note 1545680 to this same file in the offline VM; single text fragment, unlike the RTF-only vendor notes). Revit 2026 lists the note ITSELF in its
header's ElementParents.m_deletion; the clone used to keep the template id there and the parents check refused the build. The product build
must succeed, carry the NEW id (not the template id) in its header, and leave the original byte-identical; VM b59 judged it.
A template from another file (Snowdon Structural 2026 base) must be a clean REFUSED, not an AssertionError traceback.
Local-only sample and witness; skipped when absent."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_text_gen.py')
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
C = os.path.expanduser('~/rvt-research/corpus/2026'); S = os.path.join(C, '54_Snowdon_Towers_Sample_HVAC.rvt')
TF = os.path.expanduser('~/c1x-opusadds-work/wit26hvactext/text.rvt'); TID = 1545680
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'no Snowdon HVAC 2026 / Revit 2026 text witness')
class T(unittest.TestCase):
    def test_builds_with_own_id_in_deletion_parents(self):
        os.environ['RVT_GEOM'] = '1'
        import rvtgen
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, S, TF, str(TID), '2.0', '2.0', 'C4X 26', out], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); nid = int(r.stdout.split('TextNote id')[1].split()[0])
            hd = bytes(rvtgen.Gen(out).template(nid)['hdr'])
            self.assertNotIn(TID.to_bytes(8, 'little'), hd); self.assertEqual(hd.count(nid.to_bytes(8, 'little')), 2)
        self.assertEqual(h(S), h0)
    def test_new_id_equals_template_id(self):
        """Snowdon Structural 2026 with its own Revit witness note (wit26structtext, 1037167): the base's next id IS the witness id, so the
        header already holds the new id twice; the first remap guard counted after the id write and stopped with a raw AssertionError."""
        B = os.path.join(C, '55_Snowdon_Towers_Sample_Structural.rvt'); BT = os.path.expanduser('~/c1x-opusadds-work/wit26structtext/text.rvt')
        if not (os.path.exists(B) and os.path.exists(BT)): self.skipTest('no Snowdon Structural 2026 / its Revit text witness')
        h0 = h(B)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, B, BT, '1037167', '2.0', '2.0', 'C4X 26', out], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('TextNote id 1037167', r.stdout)
        self.assertEqual(h(B), h0)
    def test_other_file_template_refused_clean(self):
        B = os.path.join(C, '55_Snowdon_Towers_Sample_Structural.rvt')
        if not os.path.exists(B): self.skipTest('no Snowdon Structural 2026')
        h0 = h(B)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, B, TF, str(TID), '2.0', '2.0', 'C4X 26', out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(h(B), h0)
if __name__ == '__main__': unittest.main()
