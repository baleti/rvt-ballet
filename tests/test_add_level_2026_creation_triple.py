"""Level ADD on vendor Snowdon Site 2026 (c4x-opusadds 2026-11-24): the template level lives in Gen's default partition (/100), where the old
max-(f1,f0) ElemTable pick gave the new row (1018,1080,1080); Revit 2026 opened that output clean but SILENTLY DROPPED the new level (VM b45,
readback 2 of 2 fail b53), the same drop as Electrical 2026 (b35). On 2026 the new row must take the partition's newest CREATION episode
(1079,1079,1079), vcheck 0 warnings, VM b54. Local-only corpus sample; skipped when absent."""
import os, struct, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
PATHS = list(sys.path[:4])
S = os.path.expanduser('~/rvt-research/corpus/2026/59_Snowdon_Towers_Sample_Site.rvt')
@unittest.skipUnless(os.path.exists(S), 'no Snowdon Site 2026 sample')
class T(unittest.TestCase):
    def test_new_row_is_newest_creation_episode(self):
        import rvtgen
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen.py'), S, out, 'Level C4X', '123.5'], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            nid = int(r.stdout.split('new level id ')[1].split()[0])
            g = rvtgen.Gen(out); f0, f1, f2 = struct.unpack_from('<3I', g._etrows()[nid], 8)
            ref = rvtgen.Gen(S).best_triple(own_partition=True, by_created=True)
            self.assertEqual((f0, f1), (f1, f1)); self.assertEqual((f0, f1, f2), tuple(ref))
    def test_refuses_when_creation_row_also_mixed(self):
        """Hostile: when the partition's newest creation row ALSO has f0 != f1 (not VM-proven on 2026) the tool must REFUSE, write nothing and leave
        the original byte-identical. No sample has that layout, so best_triple is forced to (5, 6, 6) in a child process."""
        import hashlib
        h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest(); h0 = h(S)
        tool = os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen.py')
        code = ('import sys, runpy; sys.path[:0] = %r; import rvtgen; rvtgen.Gen.best_triple = lambda self, **k: (5, 6, 6); '
                'sys.argv = [%r, %r, sys.argv[1], "Level C4X", "123.5"]; runpy.run_path(%r, run_name="__main__")') % (PATHS, tool, S, tool)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, '-c', code, out], capture_output=True, text=True, timeout=3600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertFalse(os.path.exists(out))
        self.assertEqual(h(S), h0)
if __name__ == '__main__': unittest.main()
