"""Level ADD Latest grammar for the Snowdon Site layout (c4x-opusadds 2026-11-24): on the Revit 2025 witness pair (A = Revit re-save of the
Autodesk Snowdon Site 2025 sample, lvl = Revit's own level add, offline VM) the strict grammars refuse (registry counts n, n-2, n-1, n-1;
4 extra first-level-id hits after C; counter 'L3' only matching a family-owned 'Level 1'); the wide fallback reproduces Revit's Latest
BYTE-EQUAL. Default (_WIDE False) must still refuse, so other files keep the strict grammar. Same check on the Revit 2024 and 2026 Site
witness pairs (wit24site, wit26site) when present: all three years byte-equal, so the year gate of rvt_add_level_gen covers 2024-2026."""
import os, sys, unittest
WS = [os.path.expanduser(d) for d in (os.environ['WIT25SITE'].split(os.pathsep) if os.environ.get('WIT25SITE') else ['~/c1x-opusadds-work/wit%dsite' % y for y in (24, 25, 26)])]
WS = [w for w in WS if all(os.path.exists(os.path.join(w, n)) for n in ('A.rvt', 'lvl.rvt'))]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]

@unittest.skipUnless(WS, 'no Revit Site witness pair')
class SiteWide(unittest.TestCase):
    def test_byte_equal(self):
        for W in WS:
            with self.subTest(witness=os.path.basename(W)): self._one(W)
    def _one(self, W):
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
S24 = os.path.expanduser('~/rvt-research/corpus/2024/47_Snowdon_Towers_Sample_Site.rvt'); W24 = os.path.expanduser('~/c1x-opusadds-work/wit24site')
@unittest.skipUnless(os.path.exists(S24) and os.path.exists(os.path.join(W24, 'lvl.rvt')), 'no Site 2024 sample / witness')
class Site2024Product(unittest.TestCase):
    def test_product_latest_equals_revit(self):
        """rvt_add_level_gen on vendor Snowdon Site 2024 (refused before the gate was widened) builds, picks Revit 2024's own new id (1377788,
        witness wit24site) and leaves the original byte-identical. Latest is not compared to the witness: Revit's witness re-saved the file (save
        counters differ); the grammar itself is proven byte-equal on the A -> lvl pair above."""
        import hashlib, subprocess, tempfile
        h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
        h0 = h(S24)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(HERE, '..', 'tools', 'rvt_add_level_gen.py'), S24, out, 'Level C4X', '123.5'], capture_output=True, text=True, timeout=3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('new level id 1377788', r.stdout); self.assertTrue(os.path.getsize(out) > 0)
        self.assertEqual(h(S24), h0)
if __name__ == '__main__': unittest.main()
