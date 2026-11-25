"""Grid ADD on vendor Snowdon HVAC 2025 (c4x-opusadds 2026-11-25, queue item 85): grids 1-9/A-E have no existing-name counter, the 0xb8
counter holds '0' and Revit 2025 names the new grid '10' (length change, witness wit25hvacsg byte-equal in test_grid_counter_len_change).
The tool refused before (0xb8 fallback gated to 2026); with the fallback open for 2025 it must build the grid '10' with row (1099,1099,1099)
(partition creation episode), byte-equal to the VM-passed build (b78 PASS, Name exact, 0 of 10191 untouched differ) when on disk,
original byte-identical. Local-only inputs; skips without them."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit25hvacsg/grid.rvt')
REF = os.path.expanduser('~/c1x-opusadds-work/g85/grid_hvac25.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_grid_10(self):
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_grid_gen.py'), S, TF, '1544397', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-400:] + r.stderr[-400:])
            self.assertIn('name 10', r.stdout)
            sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; import rvtgen
            self.assertEqual(struct.unpack_from('<3I', rvtgen.Gen(o)._etrows()[1544330], 8), (1099, 1099, 1099))
            if os.path.exists(REF): self.assertEqual(h(o), h(REF))
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
