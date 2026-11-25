"""Grid ADD Latest: the grid name counter is the record tagged 0xb8 (byte before 7a e1 ff) in every Revit year witnessed (c4x-opusadds
2026-11-25, queue item 64). Revit's own grid adds (local-only witness pairs: Revit 2021 rme_basic '10'->'11', 2023 rst_basic '8'->'9',
2025 Snowdon Structural 'E'->'F', 2026 Snowdon HVAC '0'->'10'): the ONLY string counter of the 7a e1 ff family that changes is the 0xb8
one, and it ends holding the new grid's name. This is the invariant patch_grid relies on; a witness where another counter changes, or the
0xb8 one does not, fails here. Skips when no witness is on disk."""
import collections, os, re, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
W = os.path.expanduser('~/c1x-opusadds-work')
PAIRS = [(os.path.join(W, 'wit21rme', 'A.rvt'), os.path.join(W, 'wit21rme', 'gridxy.rvt')),
         (os.path.join(W, 'wit23', 'A.rvt'), os.path.join(W, 'wit23', 'grid.rvt')),
         (os.path.expanduser('~/c6x-tmp/witness2025g/A.rvt'), os.path.expanduser('~/c6x-tmp/witness2025g/grid.rvt')),
         (os.path.join(W, 'wit26hvacgrid', 'A.rvt'), os.path.join(W, 'wit26hvacgrid', 'grid.rvt')),
         (os.path.join(W, 'wit25hvacsg', 'A.rvt'), os.path.join(W, 'wit25hvacsg', 'grid.rvt')),
         (os.path.join(W, 'wit25structsg', 'A.rvt'), os.path.join(W, 'wit25structsg', 'grid.rvt'))]
PAIRS = [p for p in PAIRS if all(os.path.exists(f) for f in p)]
def ctr(raw):
    return collections.Counter((x.group(3)[0], x.group(2).decode('utf-16-le')) for x in
        re.finditer(rb'([\x01-\x10])\x00\x00\x00((?:[\x20-\x7e]\x00){1,16})([\x00-\xff])\x7a\xe1\xff', raw) if len(x.group(2)) == 2 * x.group(1)[0])
@unittest.skipUnless(PAIRS, 'no Revit grid witness pair on disk')
class T(unittest.TestCase):
    def test_only_b8_counter_changes(self):
        os.environ['RVT_GEOM'] = '1'
        import cfb, rvtw, rvtballet.fastquery as FQ
        def lat(f):
            Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
            return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
        for A, B in PAIRS:
            with self.subTest(pair=os.path.basename(os.path.dirname(A))):
                ga = set(FQ.levels_grids(A)['grids']); new = [g for g in FQ.levels_grids(B)['grids'] if g not in ga]
                self.assertEqual(len(new), 1)
                ca, cb = ctr(lat(A)), ctr(lat(B))
                gone, added = list((ca - cb).elements()), list((cb - ca).elements())
                self.assertEqual([t for t, _ in gone], [0xb8]); self.assertEqual(added, [(0xb8, new[0])])
if __name__ == '__main__': unittest.main()
