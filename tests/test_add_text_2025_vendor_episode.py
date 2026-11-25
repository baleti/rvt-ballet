"""Text ADD on vendor (multi-partition) Snowdon 2025 (c4x-opusadds 2026-11-25). With the global ElemTable pick the new note lands in a
partition whose newest creation episode is older (HVAC /23: pick 1101 vs 1099; Structural /22: 1059 vs 1056; Plumbing /16: 1211 vs 1207)
and Revit 2025 opened all three clean but SILENTLY DROPPED the note (VM b72, ESCAPE). With the row (cf, cf, cf), cf = the partition's
newest creation episode, the notes open clean with position exact (VM b75). The tool must write that row, byte-equal to the VM-passed
build when it is on disk, original byte-identical. Local-only inputs; skips without them."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit25hvactext/text.rvt')
REF = os.path.expanduser('~/c1x-opusadds-work/g78/hvac.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_creation_episode_row(self):
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_text_gen.py'), S, TF, '1544397', '2.0', '2.0', 'C4X TEST', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-400:] + r.stderr[-400:])
            sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; import rvtgen
            self.assertEqual(struct.unpack_from('<3I', rvtgen.Gen(o)._etrows()[1544330], 8), (1099, 1099, 1099))
            if os.path.exists(REF): self.assertEqual(h(o), h(REF))
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
