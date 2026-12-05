"""set_num on a ShaftOpening used to be accepted (Autodesk Structural 2026, shaft 768961: Top Offset and Unconnected Height, c3x-opusjudge 292).
A shaft's offsets and height decide which floors it cuts; a bare parameter write leaves the cuts at the old extent (same class as the floor/wall
offsets, Revit VM c4x-rvtdiff 2026-11-16). Refused; fails without 'Opening' in rvtballet/edit.py _setnum_geom_class."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
F = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')
@unittest.skipUnless(os.path.exists(F), 'Autodesk Structural 2026 sample absent')
class T(unittest.TestCase):
    def test_refused(self):
        os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_SETNUM_GEOM', None)
        from rvtballet import edit
        buf = open(F, 'rb').read()
        for pid, nm, v in ((-1001109, 'Top Offset', 0.5), (-1001105, 'Unconnected Height', 60.0)):
            with self.assertRaises(edit.EditError, msg=nm) as cm: edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 768961, 'pid': pid, 'param': nm, 'kind': 'Double', 'value': v})])
            self.assertIn('opening', str(cm.exception))
if __name__ == '__main__': unittest.main()
