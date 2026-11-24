"""c4x-opusyears 140: change_type of an element with geometric dependents ('connected to', 'supports', 'joined to', 'hosts', ...) is refused
by the save gate: Revit resizes the element for the new type and regenerates what is attached/joined/connected to it (same class as the
strict-twin FAILs j89s, j93, j100), a type-id swap leaves them stale. Autodesk Snowdon HVAC 2024 duct fitting 1467511 (connected to 4; its Revit-made move changes 13 connected elements, j100).
Before: risky_membership dropped those reasons for every op except move/rotate (change_type passed)."""
import os, sys, glob, unittest
from types import SimpleNamespace
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
S = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*HVAC*.rvt')) or [''])[0]


@unittest.skipUnless(os.path.exists(S), 'sample absent')
class T(unittest.TestCase):
    def test_connected_fitting_change_type_refused_2024(self):
        from rvtballet import save, edit
        os.environ.pop('RVTBALLET_CHANGETYPE_DEPS', None)
        op = {'op': 'change_type', 'eid': 1467511, 'type_eid': 1}
        ss = SimpleNamespace(edits=lambda mid: SimpleNamespace(ops=[op]))
        try: r = save.group_warning(ss, 'm', open(S, 'rb').read()) or ''
        except edit.EditError as x: r = 'REFUSED ' + str(x)
        self.assertIn('REFUSED element 1467511: change_type refused, it has dependents', r)
        self.assertIn('connected to', r)


if __name__ == '__main__': unittest.main()
