"""Sheet ADD on 4-byte-id files (Revit 2020-2023), tools/rvt_add_sheet_gen4.py (c2x-opusadds 2026-11-26). Revit's own ViewSheet.Create
witnesses on vendor rst_basic 2020/2022/2023 (open vendor, add, SaveAs) are the oracle: built on the Revit re-save of the same vendor file (A),
the tool must reproduce Revit's Global/Latest byte for byte (two u32 registries + 1, 0x6a-tagged counter S206 -> S207) and Revit's 5 records
(record, header, item, ElemTable row incl. the (f1,f1,f1) triple). A wrong template must refuse cleanly with no output, and the vendor original
must stay byte-identical. Local-only Autodesk samples and witnesses; skipped when absent. The 8-byte rvt_add_sheet_gen.py refuses these years."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_sheet_gen4.py')
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
os.environ['RVT_GEOM'] = '1'
WIT = os.path.expanduser(os.environ.get('SHEET4_WIT', '~/c2x-opusadds-work/wit'))
C = os.path.expanduser('~/rvt-research/corpus')
CASES = {2023: (36, 1480130), 2022: (30, 1474603), 2021: (24, 1474326), 2020: (18, 1474096)}
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
def have(y): return os.path.exists('%s/w%d/A.rvt' % (WIT, y)) and os.path.exists('%s/w%d/sheet.rvt' % (WIT, y))
class T(unittest.TestCase):
    def _byte_equal(self, y):
        if not have(y): self.skipTest('no Revit %d sheet witness' % y)
        import adiff, rvtgen
        A, S = '%s/w%d/A.rvt' % (WIT, y), '%s/w%d/sheet.rvt' % (WIT, y); first = CASES[y][1]; h0 = h(A)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, A, S, str(first), out], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(adiff.graw(out, 'Global/Latest'), adiff.graw(S, 'Global/Latest'))
            go, gw = rvtgen.Gen(out), rvtgen.Gen(S)
            for t in range(first, first + 5):
                a, b = go.template(t), gw.template(t)
                for k in ('hdr', 'item', 'row'): self.assertEqual(bytes(a[k]), bytes(b[k]), (t, k))
                self.assertEqual(bytes(a['rec'])[4:], bytes(b['rec'])[4:], t)      # [0:4] = previous record length, set by the chain position
        self.assertEqual(h(A), h0)
    def test_2023(self): self._byte_equal(2023)
    def test_2022(self): self._byte_equal(2022)
    def test_2021(self): self._byte_equal(2021)
    def test_2020(self): self._byte_equal(2020)
    def test_wrong_template_refuses_clean(self):
        y = 2023
        if not have(y): self.skipTest('no Revit 2023 sheet witness')
        V = '%s/%d/%d_rst_basic_sample_project.rvt' % (C, y, CASES[y][0])
        if not os.path.exists(V): self.skipTest('no rst_basic 2023')
        h0 = h(V)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, V, '%s/w%d/sheet.rvt' % (WIT, y), str(CASES[y][1] + 1), out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(h(V), h0)
if __name__ == '__main__': unittest.main()
