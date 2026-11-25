"""Grid ADD Latest: the grid name counter (tag byte 0xb8 before 7a e1 ff) may change LENGTH (c4x-opusadds 2026-11-24). Revit 2026 witness on
Autodesk Snowdon HVAC 2026 (grids 1-9, A-E, B.1): the counter held '0', Revit named the new grid '10' and rewrote count + UTF-16 text (+2 bytes).
patch_grid with grid_names must reproduce Revit's Latest BYTE-EQUAL (it raised 'grid name counter not unique' before). Rule: Revit names the
new grid the counter's successor stepped past used names; also checked on the Plumbing 2026 ('0' -> '10') and Facades 2026 (word-named
grids, counter '5' -> '6') witnesses, and on Revit 2025 Snowdon HVAC (wit25hvacsg, '10', c4x-opusadds 2026-11-25). Local-only witnesses.

A name that is NOT Revit's choice must be refused (the counter would hold a value Revit never writes)."""
import os, struct, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
WS = [w for w in [os.path.expanduser('~/c1x-opusadds-work/wit26%sgrid' % k) for k in ('hvac', 'plumb', 'fac')] + [os.path.expanduser('~/c1x-opusadds-work/wit25hvacsg')] if all(os.path.exists(os.path.join(w, n)) for n in ('A.rvt', 'grid.rvt'))]
@unittest.skipUnless(WS, 'no Revit 2026 grid witness pair')
class T(unittest.TestCase):
    def test_byte_equal(self):
        for W in WS:
            with self.subTest(witness=os.path.basename(W)): self._one(W)
    def _one(self, W):
        os.environ['RVT_GEOM'] = '1'
        import cfb, rvtw, rvt_level_latest_patch as P, rvtballet.fastquery as FQ, rvt_geometry as G
        def lat(f):
            Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
            return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
        A, B = os.path.join(W, 'A.rvt'), os.path.join(W, 'grid.rvt')
        na = list(FQ.levels_grids(A)['grids']); new = [x for x in FQ.levels_grids(B)['grids'] if x not in na]; self.assertEqual(len(new), 1)
        ix = G.file_geometry_index(A); lv = sorted(e for e, v in ix.items() if str(v) == 'Level'); gr = sorted(e for e, v in ix.items() if str(v) == 'Grid')
        nid = sorted(set(e for e, v in G.file_geometry_index(B).items() if str(v) == 'Grid') - set(gr))[0]
        self.assertEqual(P.patch_grid(lat(A), lv, gr, nid, new[0], grid_names=na, counter_fallback=True)[0], lat(B))
        with self.assertRaises(AssertionError): P.patch_grid(lat(A), lv, gr, nid, new[0] + '1', grid_names=na, counter_fallback=True)
if __name__ == '__main__': unittest.main()
