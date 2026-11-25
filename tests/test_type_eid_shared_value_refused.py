"""c4x-opusyears 159: set_type_eid rewrites every NamedParam.m_elemId / Identifier.m_id64 of the symbol record that holds the old id
(Revit pair c1xeid swaps all copies of the edited parameter's id). When a SECOND element-id parameter of the same symbol points at the
same element, that parameter would change too (Revit changes only the edited one). The edit must be refused, nothing written.
Synthetic: a fake trace log, no model file needed (the year is faked through a stub cfb module)."""
import os, sys, types
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
from rvtballet import edit


class _S:
    def __init__(self, d): self.data = d


def _stub_cfb():
    m = types.ModuleType('cfb')
    m.CFB = lambda b: types.SimpleNamespace(streams=lambda: {'BasicFileInfo': _S('2024'.encode('utf-16le'))})
    return m


def _log(second_pid_same_value):
    # (depth, field, start, end, value): two NamedParams; the edited one (pid -5) and another (pid -6)
    L = [(0, 'NamedParam.m_paramId', 100, 108, 'EID(%d)' % ((1 << 64) - 5)), (0, 'NamedParam.m_elemId', 110, 118, 'EID(700)')] + [(0, 'Pad.m_x', 120 + i, 121 + i, '0') for i in range(14)] + [
         (0, 'NamedParam.m_paramId', 200, 208, 'EID(%d)' % ((1 << 64) - 6)), (0, 'NamedParam.m_elemId', 210, 218, 'EID(%d)' % (700 if second_pid_same_value else 701))]
    return L


def _run(same):
    log = _log(same)
    tr = {500: (None, None, {'class': 'FamilySymbol'}, log), 700: (None, None, {'class': 'FamilySymbol'}, []), 701: (None, None, {'class': 'FamilySymbol'}, []),
          800: (None, None, {'class': 'FamilySymbol'}, [])}
    ed = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: tr[e])))
    written = []
    ed._rec_edit = lambda e, p: written.append((e, p))
    saved = {k: getattr(edit, k) for k in ('_field64', '_refuse_if_derived_copies', '_refuse_if_symbol_referenced', '_refuse_non_type_family_param', '_hdr_follow')}
    old_cfb = sys.modules.get('cfb'); sys.modules['cfb'] = _stub_cfb()
    try:
        edit._field64 = lambda *a: None
        for k in ('_refuse_if_derived_copies', '_refuse_if_symbol_referenced', '_refuse_non_type_family_param', '_hdr_follow'): setattr(edit, k, lambda *a, **kw: None)
        try: edit._set_type_eid(ed, os.devnull, {'op': 'set_type_eid', 'eid': 500, 'pid': -5, 'target': 800})
        except edit.EditError as e: return 'refused', str(e), written
        except Exception as e: return 'other', repr(e), written      # later checks (categories) need a real file: reaching them means the new check passed
        return 'accepted', '', written
    finally:
        for k, v in saved.items(): setattr(edit, k, v)
        if old_cfb is None: sys.modules.pop('cfb', None)
        else: sys.modules['cfb'] = old_cfb


def test_shared_value_refused():
    r, msg, w = _run(True)
    assert r == 'refused' and 'another element-id parameter' in msg, (r, msg)
    assert not w


def test_distinct_value_not_refused_by_this_check():
    r, msg, w = _run(False)
    assert 'another element-id parameter' not in msg, msg


if __name__ == '__main__':
    test_shared_value_refused(); test_distinct_value_not_refused_by_this_check(); print('ok')
