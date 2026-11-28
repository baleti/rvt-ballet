"""c4x-opusyears 133: in-place family instances (named by FamilySymbol.m_ownerInstanceId) must be refused for delete / move / rotate /
change_type on every year: Revit deletes or moves the in-place family with its instance, a record-only edit leaves it orphaned or stale.
Autodesk 2020 Residential sample: instance 201267 owns symbol 201265. Before the guard, delete reached only the year gate and move the
origin check (a coincidence: the guard must name the in-place reason). A normal furniture instance must not get this refusal."""
import os, sys, glob, unittest
os.environ['RVTBALLET_CHANGETYPE_RESEARCH'] = '1'      # change_type is research-only since 2026-11-28 (stale geometry, VM); this test exercises the op's own guards/machinery
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*Residential*.rvt')) or [''])[0]
ENV = {'RVTBALLET_EDIT_BACKEND': 'rvtedit', 'RVTBALLET_ENABLE_DELETE': '1', 'RVTBALLET_ENABLE_CHANGETYPE': '1', 'RVTBALLET_CHANGETYPE_ANY_YEAR': '1'}


@unittest.skipUnless(os.path.exists(S), 'Autodesk 2020 Residential sample absent')
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = {k: os.environ.get(k) for k in ENV}; os.environ.update(ENV); cls.buf = open(S, 'rb').read()

    @classmethod
    def tearDownClass(cls):
        for k, v in cls._old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def _apply(self, op):
        from rvtballet import edit
        try: edit.apply_full(self.buf, [edit.validate_op(op)]); return 'ACCEPTED'
        except edit.EditError as x: return 'REFUSED ' + str(x)

    def test_delete_inplace_refused(self):
        self.assertIn('is an in-place family instance', self._apply({'op': 'delete', 'eid': 201267}))

    def test_owned_baluster_and_wall_owned_refused(self):
        self.assertIn('baluster/post template instance owned by railing type', self._apply({'op': 'delete', 'eid': 163727}))
        self.assertRegex(self._apply({'op': 'delete', 'eid': 205611}), 'in-place family instance|instance owned by wall')

    def test_move_inplace_refused(self):
        self.assertIn('is an in-place family instance', self._apply({'op': 'move', 'eid': 201267, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}))

    def test_segedit_fast_writer_refuses_inplace_move(self):
        import tempfile
        from rvtballet import segedit
        d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rvt')
        try: segedit.apply_ops(S, out, [{'op': 'move', 'eid': 201267, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}]); r = 'ACCEPTED'
        except Exception as x: r = '%s %s' % (type(x).__name__, x)
        self.assertIn('in-place family instance', r)
        self.assertFalse(os.path.exists(out))

    def test_normal_instance_not_flagged(self):
        self.assertNotIn('in-place family instance', self._apply({'op': 'move', 'eid': 147505, 'dx': 0.5, 'dy': 0.0, 'dz': 0.0}))


if __name__ == '__main__': unittest.main()
