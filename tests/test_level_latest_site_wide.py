"""Level ADD Latest grammar for the Snowdon Site layout (c4x-opusadds 2026-11-24): on the Revit 2025 witness pair (A = Revit re-save of the
Autodesk Snowdon Site 2025 sample, lvl = Revit's own level add, offline VM) the strict grammars refuse (registry counts n, n-2, n-1, n-1;
4 extra first-level-id hits after C; counter 'L3' only matching a family-owned 'Level 1'); the wide fallback reproduces Revit's Latest
BYTE-EQUAL. Default (_WIDE False) must still refuse, so other files keep the strict grammar."""
import os, sys, unittest
W = os.path.expanduser(os.environ.get('WIT25SITE', '~/c1x-opusadds-work/wit25site'))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]

@unittest.skipUnless(all(os.path.exists(os.path.join(W, n)) for n in ('A.rvt', 'lvl.rvt')), 'no Revit 2025 Site witness pair')
class SiteWide(unittest.TestCase):
    def test_byte_equal(self):
        os.environ['RVT_GEOM'] = '1'
        import cfb, rvtw, rvt_level_latest_patch as P, rvtballet.fastquery as FQ, rvt_geometry as GE
        def lat(f):
            Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload
            return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
        A, B = os.path.join(W, 'A.rvt'), os.path.join(W, 'lvl.rvt')
        lv = sorted(e for e, v in GE.file_geometry_index(A).items() if str(v) == 'Level'); lb = sorted(e for e, v in GE.file_geometry_index(B).items() if str(v) == 'Level')
        nid = sorted(set(lb) - set(lv))[0]; raw = lat(A); names = sorted({x['name'] for x in FQ.collect(A, cls='Level')})
        P._WIDE = False
        with self.assertRaises(AssertionError): P.patch_v2(raw, lv, nid, names=names)
        P._WIDE = True
        try: self.assertEqual(P.patch_v2(raw, lv, nid, names=names)[0], lat(B))
        finally: P._WIDE = False
if __name__ == '__main__': unittest.main()
