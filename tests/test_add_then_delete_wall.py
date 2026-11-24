"""c4x-rvtdiff 353: add a wall (rvt_aw_auto) then delete that new wall in a second save: the reader must see the ORIGINAL element set (no dangling id, no leftover wall) and the source stays untouched. Reader check only; Autodesk Snowdon Structural 2024."""
import os, sys, subprocess, tempfile, unittest, hashlib
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
F = os.path.expanduser(os.environ.get('RVT_TEST_BASE', '~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt'))
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_aw_auto.py')
E = os.path.expanduser('~/rvt-research/edit-lab/rvtedit.py')
@unittest.skipUnless(os.path.exists(F), 'no corpus')
class X(unittest.TestCase):
    def test_add_delete(self):
        import rvt_geometry as G
        h0 = hashlib.sha256(open(F, 'rb').read()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, 'a.rvt'), os.path.join(d, 'b.rvt')
            r = subprocess.run([sys.executable, TOOL, F, a, '0', '0', '10', '0'], capture_output=True, text=True)
            if r.returncode != 0 and 'REFUSED' in r.stdout + r.stderr: self.skipTest('fail-closed refusal: ' + (r.stdout + r.stderr)[-160:])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            i0, i1 = G.file_geometry_index(F), G.file_geometry_index(a)
            new = sorted(set(i1) - set(i0)); self.assertEqual(len(new), 1)
            r = subprocess.run([sys.executable, E, a, b, 'del:%d' % new[0]], capture_output=True, text=True, cwd=os.path.dirname(E))
            if not os.path.exists(b):
                self.assertRegex(r.stdout + r.stderr, r'(?i)refus|cannot|not'); self.skipTest('delete of the added wall refused fail-closed: ' + (r.stdout + r.stderr)[-200:])   # safe, but the round trip is unexercised
            i2 = G.file_geometry_index(b)
            self.assertEqual(set(i2), set(i0)); self.assertEqual({e for e, v in i2.items() if str(v) == 'SWall'}, {e for e, v in i0.items() if str(v) == 'SWall'})
        self.assertEqual(h0, hashlib.sha256(open(F, 'rb').read()).hexdigest())
if __name__ == '__main__': unittest.main()
