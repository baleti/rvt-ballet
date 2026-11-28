"""c4x-opusyears 135: change_type of a family instance with shared nested sub-instances (FamilyInstance.m_superInstanceId = eid) is refused:
Revit replaces the sub-instances with the new type's ones, a record-only type swap leaves the old ones. Autodesk Snowdon Facades 2024: window
593273 (1 nested sub-instance; earlier change_type PASS rows on it, 593871 -> 341490, predate the strict twin). Fails before the guard (accepted)."""
import os, sys, glob, unittest
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*Facades*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_CHANGETYPE': '1'}


@unittest.skipUnless(os.path.exists(S), 'Facades 2024 sample absent')
class T(unittest.TestCase):
    def setUp(self):
        self._old = {k: os.environ.get(k) for k in list(ENV) + ['RVTBALLET_CHANGETYPE_NESTED']}
        os.environ.update(ENV); os.environ.pop('RVTBALLET_CHANGETYPE_NESTED', None)

    def tearDown(self):
        for k, v in self._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def test_nesting_parent_window_refused(self):
        from rvtballet import edit
        try: edit.apply_full(open(S, 'rb').read(), [edit.validate_op({'op': 'change_type', 'eid': 593273, 'type_eid': 341490})]); r = 'ACCEPTED'
        except edit.EditError as x: r = str(x)
        self.assertIn('nested sub-instance', r)


if __name__ == '__main__': unittest.main()
