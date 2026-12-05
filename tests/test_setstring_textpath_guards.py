"""set_string addressed by OLD TEXT only (no param/pid) used to skip every name-keyed guard (c3x-opusjudge 297, Autodesk 2026 Construction template):
curtain panel type 5290 'Construction Type Id' (read-only in Revit's API: the Revit-made twin refused to set it) and its source 'Analytic Construction'
were accepted by name and by text. Now refused on all three paths; a text that is a parameter value is routed through the by-parameter path.
Control: Type Mark by text (judge1 PASS equal to the Revit twin, c3x_n297_tmark) is still accepted.
Fails without _text_match_route / STRING_READONLY in rvtballet/edit.py."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')


@unittest.skipUnless(os.path.exists(F), 'Autodesk 2026 Construction template absent')
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
        from rvtballet import edit, save
        cls.edit = edit; cls.buf = open(F, 'rb').read(); cls.pr = save._read_params(cls.buf)

    def run_op(self, op):
        self.edit.apply(self.buf, [self.edit.validate_op(op)])

    def test_readonly_refused_every_path(self):
        for nm in ('Construction Type Id', 'Analytic Construction'):
            old = self.pr[5290]['params'][nm]
            for op in ({'param': nm}, {'match': old}):
                with self.assertRaises(self.edit.EditError, msg=(nm, op)) as cm: self.run_op(dict({'op': 'set_string', 'eid': 5290, 'value': old + 'Z'}, **op))
                self.assertIn('read-only', str(cm.exception))

    def test_type_mark_by_text_still_accepted(self):
        old = self.pr[19014]['params']['Type Mark']
        self.run_op({'op': 'set_string', 'eid': 19014, 'value': old + 'Z', 'match': old})


if __name__ == '__main__': unittest.main()
