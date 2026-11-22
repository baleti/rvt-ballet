"""Level ADD Global/Latest patch with 4-byte element ids (Revit 2020-2023): tools/rvt_level_latest_patch.py (set_width(4), patch_v2)
must reproduce Revit 2023's OWN level add byte for byte. Pair = Revit-made witness on the Autodesk rst_basic 2023 sample
(offline Revit 2023 VM, tools/rvt_add_witness_vm_y.py WIT_TAGS=A,lvl): A.rvt = Revit-saved base, lvl.rvt = same session + Level.Create(55 ft),
new id 1480130. Revit registers it in 7 places (list A, B (id, 0 views), sorted id list, four variable registries with counts n, n, n-2, n-2)
and bumps the 'FOUNDATION-2700' name counter. Before the width port the patch refused 2023 (8-byte id packing, 28-byte entries, 8-byte counter trailer).
Also checks the 8-byte default is unchanged by a width switch round trip."""
import os, sys, unittest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')]
os.environ['RVT_GEOM'] = '1'
W = os.path.expanduser(os.environ.get('WIT23', '~/c1x-opusadds-work/wit23'))

def _latest(f):
    import cfb, rvtw
    Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
    return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]

@unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'lvl.rvt')), 'no Revit 2023 witness pair')
class Level2023(unittest.TestCase):
    def test_byte_identical_to_revit(self):
        import rvt_level_latest_patch as P, rvtballet.fastquery as FQ
        L = FQ.levels_grids(os.path.join(W, 'A.rvt'))['levels']
        a, b = _latest(os.path.join(W, 'A.rvt')), _latest(os.path.join(W, 'lvl.rvt'))
        P.set_width(4)
        try:
            out, _ = P.patch_v2(a, sorted(x['id'] for x in L), 1480130, names=[x['name'] for x in L])
        finally:
            P.set_width(8)
        self.assertEqual(len(out), len(b))
        self.assertEqual(out, b)
    @unittest.skipUnless(os.path.exists(os.path.join(W, 'grid.rvt')), 'no Revit 2023 grid witness')
    def test_grid_byte_identical_to_revit(self):
        # Revit 2023 Grid.Create on the same base: new id 1480130 named '9' (grids 2-8, A-I): grid list +1, C list +1, 1-char counter '8' -> '9'
        import rvt_level_latest_patch as P, rvtballet.fastquery as FQ
        sys.path.insert(0, os.path.expanduser('~/rvt-research')); import rvt_geometry as GE
        base = os.path.join(W, 'A.rvt'); Q = FQ.levels_grids(base)
        gr = sorted(e for e, v in GE.file_geometry_index(base).items() if str(v) == 'Grid')
        P.set_width(4)
        try:
            out, _ = P.patch_grid(_latest(base), sorted(x['id'] for x in Q['levels']), gr, 1480130, '9', grid_names=Q['grids'])
        finally:
            P.set_width(8)
        self.assertEqual(out, _latest(os.path.join(W, 'grid.rvt')))
    def test_8byte_patch_refuses_4byte_file(self):
        import rvt_level_latest_patch as P, rvtballet.fastquery as FQ
        L = FQ.levels_grids(os.path.join(W, 'A.rvt'))['levels']
        self.assertEqual(P.IDW, 8)
        with self.assertRaises(AssertionError):
            P.patch_v2(_latest(os.path.join(W, 'A.rvt')), sorted(x['id'] for x in L), 1480130, names=[x['name'] for x in L])

if __name__ == '__main__': unittest.main()
