"""c4x-opusyears 142: set_num on a TYPE element (mullion type 'Width on side 2', text type 'Width Factor'; default-on for 2021-2023) is refused
when placed elements use the type: Revit rebuilds them from the type value, a bare write leaves them stale (same rule as set_type_num, 3b4a79f).
The 2021-2023 VM evidence that made it default-on was all on UNUSED types (template mullion types 407/392, an unused text type).
Autodesk Commercial 2020 mullion type 28599 is used by 257 mullions (not listed under FamilyInstance). Fails before the fix (accepted)."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
COM = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*Commercial*.rvt')) or [''])[0]
CON = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*Construction*.rte')) or [''])[0]


class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in ('RVTBALLET_EDIT_BACKEND', 'RVTBALLET_TYPENUM_PLACED')}
        os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ.pop('RVTBALLET_TYPENUM_PLACED', None)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self, f, eid, value):
        from rvtballet import edit
        try: edit.apply_full(open(f, 'rb').read(), [edit.validate_op({'op': 'set_num', 'eid': eid, 'param': 'Width on side 2', 'kind': 'Double', 'value': value})]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    @unittest.skipUnless(os.path.exists(COM), 'Commercial 2020 sample absent')
    def test_used_mullion_type_refused(self):
        self.assertIn('used by 257 placed element', self._apply(COM, 28599, 0.3))

    @unittest.skipUnless(os.path.exists(CON), 'Construction 2021 template absent')
    def test_unused_template_mullion_type_still_accepted(self):
        self.assertEqual(self._apply(CON, 407, 0.25), 'ACCEPTED')


if __name__ == '__main__': unittest.main()
