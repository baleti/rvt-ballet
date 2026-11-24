"""rvt_add_level_gen on the vendor (never Revit-resaved) Snowdon Structural 2025 sample: every Level record lives in Partitions/24 while the
generator's default partition is /22. The tool must insert into the template's own partition with that partition's ElemTable triple and
build (was: REFUSED 'element has no record in Partitions/22'). Revit 2025 VM judge of this build: c4x-opusadds b23. The base must stay
byte-identical. Local-only Autodesk sample; skipped when absent."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen.py')
F = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
class T(unittest.TestCase):
    def test_builds_in_template_partition(self):
        if not os.path.exists(F): self.skipTest('sample not present')
        h0 = sha(F)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, F, out, 'LvPart 25', '61.0'], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            self.assertIn('template partition Partitions/24', r.stdout)
            self.assertTrue(os.path.exists(out))
            sys.path.insert(0, os.path.join(HERE, '..')); import rvtballet.fastquery as FQ
            L = {x['name']: x for x in FQ.levels_grids(out)['levels']}
            self.assertIn('LvPart 25', L)
        self.assertEqual(sha(F), h0)
if __name__ == '__main__': unittest.main()
