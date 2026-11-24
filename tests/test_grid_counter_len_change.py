"""Grid ADD Latest: the grid name counter (tag byte 0xb8 before 7a e1 ff) may change LENGTH (c4x-opusadds 2026-11-24). Revit 2026 witness on
Autodesk Snowdon HVAC 2026 (grids 1-9, A-E, B.1): the counter held '0', Revit named the new grid '10' and rewrote count + UTF-16 text (+2 bytes).
patch_grid with grid_names must reproduce Revit's Latest BYTE-EQUAL (it raised 'grid name counter not unique' before). Local-only witness."""
import os, struct, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
W = os.path.expanduser('~/c1x-opusadds-work/wit26hvacgrid')
@unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'grid.rvt')), 'no Revit 2026 HVAC grid witness pair')
class T(unittest.TestCase):
    def test_byte_equal(self):
        os.environ['RVT_GEOM'] = '1'
        import cfb, rvtw, rvt_level_latest_patch as P, rvtballet.fastquery as FQ, rvt_geometry as G
        def lat(f):
            Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
            return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
        A, B = os.path.join(W, 'A.rvt'), os.path.join(W, 'grid.rvt')
        na = list(FQ.levels_grids(A)['grids']); new = [x for x in FQ.levels_grids(B)['grids'] if x not in na]; self.assertEqual(new, ['10'])
        ix = G.file_geometry_index(A); lv = sorted(e for e, v in ix.items() if str(v) == 'Level'); gr = sorted(e for e, v in ix.items() if str(v) == 'Grid')
        nid = sorted(set(e for e, v in G.file_geometry_index(B).items() if str(v) == 'Grid') - set(gr))[0]
        self.assertEqual(P.patch_grid(lat(A), lv, gr, nid, '10', grid_names=na)[0], lat(B))
if __name__ == '__main__': unittest.main()
