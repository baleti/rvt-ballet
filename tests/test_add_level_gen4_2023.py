"""tools/rvt_add_level_gen4.py (EXPERIMENTAL 4-byte Level ADD, not yet VM-judged) on the Revit-saved Autodesk rst_basic 2023 base of the
Revit 2023 witness pair: the output's Global/Latest content must equal Revit's OWN level add (same base, same new id 1480130; the
name counter bump does not depend on the level name), the reader must list the new level, and the base must stay byte-identical.
Also: a 2024+ (8-byte id) file is refused with nothing written."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen4.py')
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.join(HERE, '..')]
W = os.path.expanduser(os.environ.get('WIT23', '~/c1x-opusadds-work/wit23'))
F24 = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')

def _latest(f):
    import cfb, rvtw
    Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
    return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
def _sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

class LevelGen4(unittest.TestCase):
    @unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'lvl.rvt')), 'no Revit 2023 witness pair')
    def test_latest_equals_revit_2023(self):
        base = os.path.join(W, 'A.rvt'); before = _sha(base)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, base, out, 'L23 test', '55'], capture_output=True, text=True, timeout=1500)
            self.assertEqual(r.returncode, 0, r.stdout[-300:] + r.stderr[-300:]); self.assertIn('new level id 1480130', r.stdout)
            self.assertEqual(_latest(out), _latest(os.path.join(W, 'lvl.rvt')))
            import rvtballet.fastquery as FQ
            L = {x['id']: x['name'] for x in FQ.levels_grids(out)['levels']}
            self.assertEqual(L.get(1480130), 'L23 test'); self.assertEqual(len(L), 10)
            self.assertEqual(os.listdir(d), ['o.rvt'])
        self.assertEqual(_sha(base), before)
    @unittest.skipUnless(os.path.exists(F24), 'no 2024 sample')
    def test_refuses_8byte_year(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, TOOL, F24, os.path.join(d, 'o.rvt'), 'Lx', '55'], capture_output=True, text=True, timeout=600)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])

if __name__ == '__main__': unittest.main()
