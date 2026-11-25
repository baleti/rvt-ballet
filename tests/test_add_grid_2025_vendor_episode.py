"""Grid ADD on vendor (multi-partition) Snowdon Structural 2025 (c4x-opusadds 2026-11-25): the global ElemTable pick (1059x3 into
Partitions/22, newest creation episode 1056) was SILENTLY DROPPED by Revit 2025 (VM b76, ESCAPE: the product tool wrote it); the row
(1056,1056,1056) opened clean with Name 'F' exact (VM b76). The tool must write that row, byte-equal to the VM-passed build when on disk,
original byte-identical. Local-only inputs; skips without them."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt'); TF = os.path.expanduser('~/c6x-tmp/witness2025g/grid.rvt')
REF = os.path.expanduser('~/c1x-opusadds-work/g80/grid25_cf.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_creation_episode_row(self):
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_grid_gen.py'), S, TF, '1032722', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-400:] + r.stderr[-400:])
            sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; import rvtgen
            self.assertEqual(struct.unpack_from('<3I', rvtgen.Gen(o)._etrows()[1032722], 8), (1056, 1056, 1056))
            if os.path.exists(REF): self.assertEqual(h(o), h(REF))
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
