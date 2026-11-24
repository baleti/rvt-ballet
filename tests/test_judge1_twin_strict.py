"""c4x-opusyears 78: a move/rotate case only PASSes if the Revit-made twin agrees. Synthetic: Revit changes id 5 too while our output leaves it = FAIL; twin Error = FAIL;
equal = ''. Real logs (Autodesk 2021 rst_basic, VM j87/j86) when present on this host. Fails without twin_strict_verdict."""
import os, sys, glob, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import rvt_judge1 as J
D = os.path.expanduser('~/scratch-c7x')
class T(unittest.TestCase):
    def test_synthetic(self):
        ch = {1: 'a', 5: 'b', 9: 'c'}; oh = {1: 'A', 5: 'b', 9: 'c'}
        self.assertIn('also changes 1 element', J.twin_strict_verdict('TWIN applied\n', {1: 'A', 5: 'B', 9: 'c'}, ch, oh, {1}, set()))
        self.assertEqual(J.twin_strict_verdict('TWIN applied\n', {1: 'A', 5: 'b', 9: 'c'}, ch, oh, {1}, set()), '')
        self.assertEqual(J.twin_strict_verdict('TWIN applied\n', {1: 'A', 5: 'B', 9: 'c'}, ch, oh, {1}, {5}), '')      # control-volatile id ignored
        self.assertIn('Revit refuses', J.twin_strict_verdict("FAILURE Error Can't project Analytical Model.\nTWIN applied\n", None, ch, oh, {1}, set()))
        self.assertEqual(J.twin_strict_verdict(None, None, ch, oh, {1}, set()), '')
    @unittest.skipUnless(os.path.exists(D + '/j87/out/j1t4497c2c0_j1.txt'), 'VM logs absent')
    def test_real_2021_column_multimove(self):
        rd = lambda n: open(D + '/j87/out/%s_j1.txt' % n).read()
        ctl = J.parse(rd('j1xd93d0152'))['eh'] if os.path.exists(D + '/j87/out/j1xd93d0152_j1.txt') else J.parse(open(D + '/j86/out/j1xd93d0152_j1.txt').read())['eh']
        v = J.twin_strict_verdict(rd('j1t4497c2c0'), J.parse(rd('j1t4497c2c0'))['eh'], ctl, J.parse(rd('j1o4497c2c0'))['eh'], {975217, 1436414, 1387424}, set())
        self.assertIn('also changes', v); self.assertIn('1436416', v)
if __name__ == '__main__': unittest.main()

class TExplain(unittest.TestCase):
    def test_explain_names_changed_params(self):
        o = 'ED 189068 Wall||-1|Area=10.5;Volume=3;LC0,0,1,1\nRESULT ok\n'
        t = 'ED 189068 Wall||-1|Area=9.75;Volume=3;LC0,0,1,1\nRESULT ok\n'
        r = J.twin_explain(t, o, [189068])
        self.assertEqual(len(r), 1); self.assertIn('Area: 10.5 -> 9.75', r[0]); self.assertNotIn('Volume', r[0])
    def test_explain_no_logs(self):
        self.assertEqual(J.twin_explain(None, 'x', [1]), ['TWINEXPLAIN: no detail logs'])

class TTiny(unittest.TestCase):
    def test_float_noise_only(self):
        o = 'ED 189068 Wall||-1|Volume=81.826171874998991;Area=5;BB1,2,3\nRESULT ok\n'
        t = 'ED 189068 Wall||-1|Volume=81.826171874999;Area=5;BB1,2,3\nRESULT ok\n'
        self.assertTrue(J.twin_tiny_only(t, o, [189068]))
    def test_real_change_not_tiny(self):
        o = 'ED 5 Wall||-1|Volume=81.8;BB1,2,3\n'; t = 'ED 5 Wall||-1|Volume=80.1;BB1,2,3\n'
        self.assertFalse(J.twin_tiny_only(t, o, [5]))
    def test_tail_change_not_tiny(self):
        o = 'ED 5 Wall||-1|Volume=81.826171874998991;BB1,2,3\n'; t = 'ED 5 Wall||-1|Volume=81.826171874999;BB1,2,4\n'
        self.assertFalse(J.twin_tiny_only(t, o, [5]))
    def test_missing_detail_not_tiny(self):
        self.assertFalse(J.twin_tiny_only('x', None, [5])); self.assertFalse(J.twin_tiny_only('ED 6 W||-1|A=1\n', 'ED 6 W||-1|A=1\n', [5]))
    @unittest.skipUnless(os.path.exists(D + '/j91/out'), 'VM logs absent')
    def test_real_j91_logs(self):
        import glob as G
        n = 0
        for u in G.glob(D + '/j91/out/j1u*_j1.txt'):
            v = u.replace('/j1u', '/j1v')
            if not os.path.exists(v): continue
            ids = [int(l.split()[1]) for l in open(u) if l.startswith('ED ')]
            if ids: self.assertTrue(J.twin_tiny_only(open(u).read(), open(v).read(), ids), u); n += 1
        self.assertGreaterEqual(n, 1)
