"""set_num addressed by a built-in pid used to bypass every name-based guard (c3x-opusjudge 294, Autodesk Structural 2026 sample):
- BeamSystemTag 870669 Left/Right: refused by name (CLASS_UNEXPOSED, Revit does not show them) but ACCEPTED by pid alone or by pid + another name;
- span direction symbol 887760 Top/Bottom/Left/Right: the reader classes it FamilyInstance, so the 'SpanDirectionSymbol' key never matched and the
  edit was accepted by name and by pid (Revit 2026 census: 'parameter missing', no visible effect).
Fails without _canon_builtin_name / PID_UNEXPOSED in rvtballet/edit.py. Control: a material Cost by pid alone is still accepted."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
F = os.path.expanduser('~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt')


@unittest.skipUnless(os.path.exists(F), 'Autodesk Structural 2026 sample absent')
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
        for k in ('RVTBALLET_SETNUM_GEOM', 'RVTBALLET_NUM_UNMEASURED'): os.environ.pop(k, None)
        from rvtballet import edit
        cls.edit = edit; cls.buf = open(F, 'rb').read()

    def run_op(self, **kw):
        e = self.edit
        e.apply(self.buf, [e.validate_op(dict({'op': 'set_num', 'kind': 'Double'}, **kw))])

    def test_beam_system_tag_by_pid(self):
        for pid in (-1013416, -1013417):
            for extra in ({}, {'param': 'Comments'}):
                with self.assertRaises(self.edit.EditError, msg=(pid, extra)): self.run_op(eid=870669, pid=pid, value=0.5, **extra)

    def test_span_symbol(self):
        for pid, nm in ((-1014001, 'Top'), (-1014002, 'Bottom'), (-1014003, 'Left'), (-1014004, 'Right')):
            with self.assertRaises(self.edit.EditError, msg=pid) as cm: self.run_op(eid=887760, pid=pid, value=0.5)
            self.assertIn('span direction', str(cm.exception))
        with self.assertRaises(self.edit.EditError) as cm: self.run_op(eid=887760, param='Top', value=0.5)
        self.assertIn('span direction', str(cm.exception))

    def test_material_cost_by_pid_still_accepted(self):
        self.run_op(eid=779482, pid=-1001205, value=12.5)


if __name__ == '__main__': unittest.main()
