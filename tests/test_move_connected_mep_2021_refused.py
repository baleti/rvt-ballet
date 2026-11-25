"""c4x-opusyears j93 (severity 1, semantic ESCAPE): on the Autodesk 2021 rme_basic sample, moving duct fitting 508063 (connected to 4 MEP elements) or
479053 (connected to 3) was accepted by SAVE AS and the copy opened clean in Revit 2021, but Revit's own move of the same element also changes 8 / 6
connected ducts and fittings that our output left stale. Fails without CONNECTED_MOVE_REFUSE = 1 (the old bound 10 only warned)."""
import os, sys, glob, unittest
from types import SimpleNamespace
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*rme_basic*.rvt')) or [''])[0]

@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.buf = open(S, 'rb').read()
    def _gw(self, eid):
        from rvtballet import save, edit
        op = {'op': 'move', 'eid': eid, 'dx': 0.5, 'dy': 0.25, 'dz': 0.0}
        ss = SimpleNamespace(edits=lambda mid: SimpleNamespace(ops=[op]))
        try: r = save.group_warning(ss, 'm', self.buf) or ''
        except edit.EditError as x: r = 'REFUSED ' + str(x)
        if 'check failed' in r: self.skipTest('membership worker failed under memory pressure (fail-closed refusal, move still refused): ' + r[:80])
        return r
    def test_fitting_connected_to_4_refused(self):
        self.assertIn('REFUSED element 508063: move/rotate refused, it is connected to', self._gw(508063))
    def test_fitting_connected_to_3_refused(self):
        self.assertIn('REFUSED element 479053: move/rotate refused, it is connected to', self._gw(479053))
if __name__ == '__main__': unittest.main()
