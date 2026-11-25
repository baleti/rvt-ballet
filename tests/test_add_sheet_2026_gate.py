"""Sheet ADD 2026 gate (c4x-opusadds 2026-11-25): rvt_add_sheet_gen on vendor Snowdon HVAC 2026 with the per-file Revit 2026 witness as
template must WRITE (gate open after VM b71: Revit 2026 opens it clean, only the 5 replayed ids differ, and the sheet, its view and
SketchPlane read back equal to Revit's own ViewSheet.Create twin), leave the original byte-identical and add exactly one sheet.
Local-only inputs; skips without them."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
S = os.path.expanduser('~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit26hvacsheet/sheet.rvt')
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local 2026 HVAC base / witness missing')
class T(unittest.TestCase):
    def test_writes(self):
        h0 = hashlib.sha256(open(S, 'rb').read()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_sheet_gen.py'), S, TF, '1545680', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-500:] + r.stderr[-500:])
            sys.path.insert(0, ROOT); import rvtballet.fastquery as F
            before = {x['number'] for x in F.sheets(S)}
            self.assertEqual([x['number'] for x in F.sheets(o) if x['number'] not in before], ['M003'])
        self.assertEqual(hashlib.sha256(open(S, 'rb').read()).hexdigest(), h0)
if __name__ == '__main__': unittest.main()
