"""set_num on CopyWatchProperties (Copy/Monitor settings) used to be accepted for all 4 stored Doubles (Autodesk HVAC 2024, element 1363939,
'Offset Level' -1016006 and -1016012/13/14) although no Revit readback has measured whether Revit shows them (c3x-opusjudge 282). Refused until
measured. Fails without NUM_CLASS_UNMEASURED in rvtballet/edit.py _set_num_by_pid."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
F = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
@unittest.skipUnless(os.path.exists(F), 'Autodesk HVAC 2024 sample absent')
class T(unittest.TestCase):
    def test_refused(self):
        os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_NUM_UNMEASURED', None)
        from rvtballet import edit
        buf = open(F, 'rb').read()
        with self.assertRaises(edit.EditError) as cm: edit.apply(buf, [edit.validate_op({'op': 'set_num', 'eid': 1363939, 'pid': -1016006, 'param': 'Offset Level', 'kind': 'Double', 'value': 0.25})])
        self.assertIn('Copy/Monitor', str(cm.exception))
        self.assertEqual(open(F, 'rb').read()[:64], buf[:64])
if __name__ == '__main__': unittest.main()
