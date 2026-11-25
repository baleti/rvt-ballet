"""c4x-opusyears 156 (Revit VM j117b FAIL 'parameter missing', Autodesk Snowdon HVAC 2024): duct fitting symbol 671119 stores a NamedParam for the
family's INSTANCE parameter 'Shoulder Length' (ParamElemFamily m_instanceParam = 1); set_type_num wrote it and Revit showed no such type parameter.
Now refused; a true type parameter (air terminal Slot Width, m_instanceParam 0) still passes this check. Fails before the fix."""
import os, sys, glob, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
HV = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*HVAC*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_TYPEPARAM': '1', 'RVTBALLET_TYPEPARAM_REFS': '1', 'RVTBALLET_TYPEPARAM_DERIVED': '1', 'RVTBALLET_TYPENUM_PLACED': '1'}


class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in ENV}; os.environ.update(ENV)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self, eid, param, value):
        from rvtballet import edit
        try: edit.apply_full(open(HV, 'rb').read(), [edit.validate_op({'op': 'set_type_num', 'eid': eid, 'param': param, 'value': value})]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    @unittest.skipUnless(os.path.exists(HV), 'Snowdon HVAC 2024 sample absent')
    def test_instance_param_on_symbol_refused_type_param_allowed(self):
        self.assertIn('INSTANCE parameter', self._apply(671119, 'Shoulder Length', 0.333333))
        self.assertEqual(self._apply(1379030, 'Slot Width', 0.2), 'ACCEPTED')      # other guards lifted by ENV (research), the type parameter passes this check


if __name__ == '__main__': unittest.main()
