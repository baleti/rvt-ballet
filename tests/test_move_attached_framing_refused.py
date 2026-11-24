"""c4x-opusyears 74 (severity 1, semantic ESCAPE): moving/rotating an element that framing ends attach to (m_endStructId / m_otherId) or that owns a coupled
analytical model must be refused. Revit VM twin j87 (2021 + 2022 rst_basic, structural column 1436414 +0.5/+0.25 ft): Revit's own move also changes braces
1436416/1437055, beam 1046402, analytical column 1436415, analytical beams, Hub nodes and a LineLoad; our output moved only the column and still opened clean,
so the old-vs-new judge said PASS. Fails without edit._refuse_attached (the move was accepted). A door move on the same file stays accepted."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*rst_basic*.rvt')) or [''])[0]

@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_PRE2024_OPS='1'); os.environ.pop('RVTBALLET_MOVE_ANY', None); os.environ.pop('RVTBALLET_ATTACH_CHECK', None)
        cls.buf = open(S, 'rb').read()
    def _apply(self, op):
        from rvtballet import edit
        try: edit.apply_full(self.buf, [edit.validate_op(op)]); return ''
        except Exception as x: return str(x)
    def test_column_with_attached_framing_move_refused(self):
        self.assertIn('attached to it', self._apply({'op': 'move', 'eid': 1436414, 'dx': 0.5, 'dy': 0.25, 'dz': 0.0}))
    def test_column_with_attached_framing_rotate_refused(self):
        self.assertIn('attached to it', self._apply({'op': 'rotate', 'eid': 1436414, 'deg': 90}))
    def test_unattached_door_move_still_accepted(self):
        self.assertEqual(self._apply({'op': 'move', 'eid': 975217, 'dx': 0.5, 'dy': 0.25, 'dz': 0.0}), '')
if __name__ == '__main__': unittest.main()
