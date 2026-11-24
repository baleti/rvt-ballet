"""tools/rvt_add_grid_gen4.py (EXPERIMENTAL 4-byte Grid ADD, not yet VM-judged) on the Revit-saved Autodesk rst_basic 2023 base of the
Revit 2023 witness pair: parallel copy of grid '8' (195261) named '9', 6 ft along its plane normal. The output's Global/Latest content
must equal Revit's OWN grid add (same base, same new id 1480130, same name '9'), the reader must list grid '9', the base stays
byte-identical; a name that is not the counter's successor is refused with nothing written.
c4x-opusadds 2026-11-23: with RVTBALLET_GRID_TRACKER=0 the same add is REFUSED (the new grid crosses the letter grids and GCSTracker 103632 is non-empty;
Revit 2023 keeps that cache stale when it opens our add, b14); the Latest comparison runs with RVTBALLET_GRID_STALE_TRACKER=1."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(HERE, '..', 'tools', 'rvt_add_grid_gen4.py')
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.join(HERE, '..')]
W = os.path.expanduser(os.environ.get('WIT23', '~/c1x-opusadds-work/wit23'))

def _latest(f):
    import cfb, rvtw
    Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
    return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
def _sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

@unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'grid.rvt')), 'no Revit 2023 witness pair')
class GridGen4(unittest.TestCase):
    def test_latest_equals_revit_2023(self):
        base = os.path.join(W, 'A.rvt'); before = _sha(base)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, TOOL, base, out, '195261', '9', '6'], capture_output=True, text=True, timeout=1500, env=dict(os.environ, RVTBALLET_GRID_STALE_TRACKER='1'))
            self.assertEqual(r.returncode, 0, r.stdout[-300:] + r.stderr[-300:]); self.assertIn('new grid id 1480130', r.stdout)
            self.assertEqual(_latest(out), _latest(os.path.join(W, 'grid.rvt')))
            import rvtballet.fastquery as FQ
            self.assertIn('9', FQ.levels_grids(out)['grids'])
            self.assertEqual(os.listdir(d), ['o.rvt'])
        self.assertEqual(_sha(base), before)
    def test_crossing_grid_with_tracker_refused(self):
        base = os.path.join(W, 'A.rvt'); before = _sha(base); env = dict(os.environ, RVTBALLET_GRID_TRACKER='0'); env.pop('RVTBALLET_GRID_STALE_TRACKER', None)
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, TOOL, base, os.path.join(d, 'o.rvt'), '195261', '9', '6'], capture_output=True, text=True, timeout=1500, env=env)
            self.assertNotEqual(r.returncode, 0); self.assertIn('GCSTracker', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(_sha(base), before)
    def test_default_is_tracker_rule(self):
        # item 36: with no env the tool must behave exactly as RVTBALLET_GRID_TRACKER=1 (same exit, same output bytes), not the old refusal
        base = os.path.join(W, 'A.rvt'); before = _sha(base); res = []
        for extra in ({}, {'RVTBALLET_GRID_TRACKER': '1'}):
            env = dict(os.environ, **extra)
            if not extra: env.pop('RVTBALLET_GRID_TRACKER', None)
            env.pop('RVTBALLET_GRID_STALE_TRACKER', None)
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, 'o.rvt')
                r = subprocess.run([sys.executable, TOOL, base, out, '195253', '9', '4.916'], capture_output=True, text=True, timeout=1500, env=env)
                self.assertNotIn('Traceback', r.stderr); self.assertNotIn('keeps it stale', r.stdout + r.stderr)
                res.append((r.returncode, _sha(out) if os.path.exists(out) else None))
        self.assertEqual(res[0], res[1]); self.assertEqual(_sha(base), before)
    def test_non_successor_name_refused(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, TOOL, os.path.join(W, 'A.rvt'), os.path.join(d, 'o.rvt'), '195261', 'Q', '6'], capture_output=True, text=True, timeout=1500)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])

if __name__ == '__main__': unittest.main()
