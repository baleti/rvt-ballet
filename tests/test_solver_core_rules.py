"""solver core rules vs Revit's own saves (Autodesk-sample witness pairs in ~/c2x-diff, made by tools/rvt_diff_vm.py; skipped when absent).
Each case is a Revit base->after pair; the rule must reproduce Revit's stream exactly (free inputs: GUIDs, time, user, path)."""
import os, sys, glob, struct, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.expanduser('~/c2x-diff')


def pair(tag):
    d = os.path.join(W, tag)
    b = glob.glob(d + '/base.r*'); a = [f for f in glob.glob(d + '/after.*') if not f.endswith('.json')]
    if len(b) != 1 or len(a) != 1: raise unittest.SkipTest('witness pair %s not on this host' % tag)
    from solver.container import Container
    return Container(b[0]), Container(a[0])


class CoreRules(unittest.TestCase):
    def score(self, tag):
        from solver import score_core
        r = score_core.score_pair(os.path.join(W, tag))
        if r is None: raise unittest.SkipTest('witness pair %s not on this host' % tag)
        self.assertNotIn('error', r, r.get('tb'))
        return r['v']

    def test_contents_episode_word_carries(self):
        """Contents header episode word ff 00 00 00 -> 00 01 00 00 (u32 carry); a byte +1 crashed / wrapped (2026 template pair)"""
        b, a = pair('c2ceh26')
        from solver.rules import core as R
        p, _ = R.pred_contents_c6(b, R.free(b, a))
        self.assertEqual(R.contents_view(p), R.contents_view(a.raw['Contents']))
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
        import rvt_contents_episode as C
        q = C.contents_next(b.raw['Contents'])      # lab tool, all counters +1 (this base keeps counter 6 too, so compare the header only)
        self.assertEqual(q[:24], a.raw['Contents'][:24])

    def test_dit_c6_preview_rule(self):
        """preview-less template keeps DIT counter 6 (aflr24, 2024); project with a preview advances it (mark25, 2025)"""
        for tag in ('aflr24', 'mark25'):
            v = self.score(tag)
            self.assertEqual(v['core.dit'][0], 'MATCH', (tag, v['core.dit']))
            self.assertEqual(v['core.contents'][0], 'MATCH', (tag, v['core.contents']))

    def test_noop_resave(self):
        """no committed transaction: no new episode, History unchanged (c1xdel_sheet251, 2024)"""
        v = self.score('c1xdel_sheet251')
        for k in ('core.dit', 'core.history', 'core.bfi', 'core.contents', 'core.projinfo'):
            self.assertEqual(v[k][0], 'MATCH', (k, v[k]))

    def test_param_edit_bookkeeping(self):
        """one string parameter (Mark) edited by Revit 2025 and 2026: every bookkeeping stream reproduced"""
        for tag in ('mark25', 'c4xcm4'):
            v = self.score(tag)
            for k in ('core.dit', 'core.history', 'core.bfi', 'core.contents', 'core.projinfo'):
                self.assertEqual(v[k][0], 'MATCH', (tag, k, v[k]))


if __name__ == '__main__':
    unittest.main()


class NoopCompose(unittest.TestCase):
    def test_noop_saveas_bookkeeping(self):
        """solver.save.noop on a Revit-saved 2026 base: only DIT/BFI/Contents/ProjectInformation change, the single partition is renamed N+1,
        BFI keeps the document GUID (it must stay in History), DIT/Contents follow the no-op rules, ElemTable and records untouched"""
        import tempfile
        b, a = pair('c4xcm4')
        from solver import save
        from solver.container import Container
        from solver.rules import core as R
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, 'o.rvt')
            r = save.noop(b.path, out)
            self.assertEqual(r['changed'], ['BasicFileInfo', 'Contents', 'Global/DocumentIncrementTable', 'ProjectInformation'])
            o = Container(out)
            self.assertEqual(o.layers(), ['Partitions/%d' % (int(b.layers()[0].split('/')[1]) + 1)])
            self.assertEqual(o.rows(), b.rows())
            self.assertEqual(o.inflated('Global/History'), b.inflated('Global/History'))
            g = [m.group(0) for m in R.GUIDRE.finditer(o.raw['BasicFileInfo'])]; gb = [m.group(0) for m in R.GUIDRE.finditer(b.raw['BasicFileInfo'])]
            self.assertEqual(g, gb)                                                     # document GUID kept on a no-op
            self.assertEqual(len(o.raw['Global/DocumentIncrementTable']), len(a.raw['Global/DocumentIncrementTable']))      # Revit's next save has the same stored DIT size
            from rvtballet import save as S
            S._refuse_bad_output(open(out, 'rb').read(), open(b.path, 'rb').read())   # product damage gate
