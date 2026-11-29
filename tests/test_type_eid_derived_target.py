"""c4x-opusyears 189/190, synthetic (no model file):
189: set_type_eid must refuse a FamilySymbol TARGET that is a derived symbol (FamilySymbol.m_masterId set; Revit never offers it,
     e.g. 2024 Structural 1012378) or the type of an in-place family (m_ownerInstanceId set).
190: set_type_material on a derived FamilySymbol (m_masterId set) must be refused like set_type_num/set_type_eid (item 147).
On the real samples older guards refuse these cases first, so the new guards are defence in depth; this test isolates them with
stubs and fails without them (the edit goes on and is accepted / reaches the writer)."""
import os, sys, types
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
from rvtballet import edit, fastquery


class _S:
    def __init__(self, d): self.data = d


def _cfb_stub():
    m = types.ModuleType('cfb'); m.CFB = lambda b: types.SimpleNamespace(streams=lambda: {'BasicFileInfo': _S('2024'.encode('utf-16le'))})
    return m


def _with_stubs(fields, fn):
    saved = {k: getattr(edit, k) for k in ('_field64', '_refuse_if_derived_copies', '_refuse_if_symbol_referenced', '_refuse_non_type_family_param', '_hdr_follow')}
    old_cfb, old_scan = sys.modules.get('cfb'), fastquery.scan
    edit._field64 = lambda ed, e, f: fields.get((e, f))
    for k in ('_refuse_if_derived_copies', '_refuse_if_symbol_referenced', '_refuse_non_type_family_param', '_hdr_follow'): setattr(edit, k, lambda *a, **k: None)
    sys.modules['cfb'] = _cfb_stub()
    fastquery.scan = lambda *a, **k: {'arrays': {'id': [500, 600, 700], 'cat': [-2000151, -2000151, -2000151]}}
    try: return fn()
    except edit.EditError as e: return 'refused: ' + str(e)
    finally:
        for k, v in saved.items(): setattr(edit, k, v)
        fastquery.scan = old_scan
        if old_cfb is None: sys.modules.pop('cfb', None)
        else: sys.modules['cfb'] = old_cfb


def _type_eid(fields):
    log = [(0, 'NamedParam.m_paramId', 100, 108, 'EID(42)'), (0, 'NamedParam.m_elemId', 108, 116, 'EID(600)')]
    tr = {500: (None, None, {'class': 'FamilySymbol'}, log), 600: (None, None, {'class': 'FamilySymbol'}, []), 700: (None, None, {'class': 'FamilySymbol'}, [])}
    ed = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: tr[e])), _rec_edit=lambda *a: None)
    return _with_stubs(fields, lambda: (edit._set_type_eid(ed, os.devnull, {'op': 'set_type_eid', 'eid': 500, 'pid': 42, 'target': 700}), 'accepted')[1])


def _type_mat(fields):
    log = [(0, 'Symbol.m_renderStyleId', 100, 108, 'EID(751)')]
    tr = {378: (None, None, {'class': 'FamilySymbol'}, log), 1075: (None, None, {'class': 'MaterialElem'}, [])}
    ed = types.SimpleNamespace(g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: tr[e])), _rec_edit=lambda *a: None)
    return _with_stubs(fields, lambda: (edit._set_type_material(ed, os.devnull, {'op': 'set_type_material', 'eid': 378, 'target': 1075}), 'accepted')[1])


def main():
    bad = []
    r = _type_eid({(700, 'FamilySymbol.m_masterId'): 650})
    print('189 derived target:', r[:150])
    if 'target 700 is a derived symbol' not in r: bad.append('189 derived target not refused')
    r = _type_eid({(700, 'FamilySymbol.m_ownerInstanceId'): 900})
    print('189 in-place target:', r[:150])
    if 'in-place family' not in r: bad.append('189 in-place target not refused')
    r = _type_eid({})
    print('189 plain target:', r[:150])
    if 'derived symbol' in r or 'in-place' in r: bad.append('189 plain target refused by the new guard')
    r = _type_mat({(378, 'FamilySymbol.m_masterId'): 377})
    print('190 derived material:', r[:150])
    if 'is a derived symbol of type 377' not in r: bad.append('190 derived symbol material not refused')
    r = _type_mat({})
    print('190 master material:', r[:150])
    if 'derived symbol' in r: bad.append('190 plain symbol refused by the new guard')
    print('FAIL' if bad else 'PASS', bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
