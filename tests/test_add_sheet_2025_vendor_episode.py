"""Sheet ADD on vendor (multi-partition) Snowdon HVAC 2025 (c4x-opusadds 2026-11-25, queue item 82): the global ElemTable pick (f0 1101
into Partitions/23, newest creation episode 1099) is the pattern Revit 2025 silently drops for text (VM b72) and grids (VM b76); vcheck
flags it ERROR (g82 product build). The tool must write the 5 new rows as (1099,1099,1099), byte-equal to the VM-judged build (b77) when
on disk, original byte-identical. Local-only inputs (template = Revit 2025's own ViewSheet.Create on the same file); skips without them."""
import hashlib, os, struct, subprocess, sys, tempfile, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt'); TF = os.path.expanduser('~/c1x-opusadds-work/wit25hvacsg/sheet.rvt')
REF = os.path.expanduser('~/c1x-opusadds-work/g82/sheetcf_hvac.rvt')
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
@unittest.skipUnless(os.path.exists(S) and os.path.exists(TF), 'local inputs missing')
class T(unittest.TestCase):
    def test_creation_episode_rows(self):
        h0 = h(S)
        with tempfile.TemporaryDirectory() as d:
            o = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rvt_add_sheet_gen.py'), S, TF, '1544397', o], capture_output=True, text=True, timeout=1800)
            self.assertTrue(os.path.exists(o), r.stdout[-400:] + r.stderr[-400:])
            sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]; import rvtgen
            rows = rvtgen.Gen(o)._etrows()
            for e in range(1544330, 1544335): self.assertEqual(struct.unpack_from('<3I', rows[e], 8), (1099, 1099, 1099), e)
            if os.path.exists(REF): self.assertEqual(h(o), h(REF))
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
