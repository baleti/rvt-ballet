"""c4x-opusyears 141 (synthetic): when the membership/dependents check cannot run (e.g. the worker crashes under a 3 GB memory scope, seen on
2021 rme_basic), SAVE AS used to write move/rotate/delete/change_type with only a 'could not check ... verify in Revit' warning, i.e. without
the connected/joined/attached/group refusals. Those ops are now refused; parameter edits keep the warning. Fails before the fix."""
import os, sys, unittest
from types import SimpleNamespace
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)


class T(unittest.TestCase):
    def _gw(self, op):
        from rvtballet import save, edit
        old = save.membership
        def boom(*a, **k): raise RuntimeError('group/design-option check failed: worker crashed')
        save.membership = boom
        try:
            ss = SimpleNamespace(edits=lambda mid: SimpleNamespace(ops=[op]))
            try: return save.group_warning(ss, 'm', b'') or ''
            except edit.EditError as x: return 'REFUSED ' + str(x)
        finally: save.membership = old

    def test_geometry_ops_refused(self):
        for op in ({'op': 'move', 'eid': 5, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}, {'op': 'rotate', 'eid': 5, 'deg': 90.0}, {'op': 'delete', 'eid': 5}, {'op': 'change_type', 'eid': 5, 'type_eid': 6}):
            self.assertTrue(self._gw(op).startswith('REFUSED could not check the dependents'), op)

    def test_parameter_edit_keeps_warning(self):
        r = self._gw({'op': 'set_string', 'eid': 5, 'param': 'Comments', 'value': 'x', 'kind': 'AString', 'field': 'ParamValueAString.m_value'})
        self.assertTrue(r.startswith('could not check whether'), r)


if __name__ == '__main__': unittest.main()
