"""c4x-opusyears 173: set_type_num's docstring promised 'the parameter has no formula' but nothing checked it: a type value of a
formula-driven family parameter (Family.m_familyParams m_params entry with m_oExpression; 24 of 348 type params on the Autodesk 2024
Construction template) or a reporting parameter (m_reporting) was writable. _refuse_non_type_family_param now refuses both. Synthetic
records (rvt_xcache stubbed); fails without the fix."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.expanduser('~/rvt-research'))
from rvtballet import edit


class EID:
    def __init__(s, n): s.n = n
    def __str__(s): return 'EID(%d)' % s.n
    __repr__ = __str__      # real EIDs print as EID(n) inside a dict's str()


def _recs(entry):
    pe = {'m_instanceParam': 0, 'm_pParamDef': {'obj': {'m_readOnly': 0, 'm_userVisible': 1, 'm_caption': 'Width'}}}
    fam = {'m_familyParams': {'obj': {'m_params': [entry] if entry else []}}}
    return {(500, 'ParamElemFamily'): {'fields': pe}, (77, 'Family'): {'fields': fam}}


def _run(entry):
    m = types.ModuleType('rvt_xcache'); m.get_x_ro = lambda src: {'recs': _recs(entry)}
    old = sys.modules.get('rvt_xcache'); sys.modules['rvt_xcache'] = m
    try: edit._refuse_non_type_family_param(os.devnull, 500, 9); return 'accepted'
    except edit.EditError as e: return 'refused: ' + str(e)
    finally:
        if old is None: sys.modules.pop('rvt_xcache', None)
        else: sys.modules['rvt_xcache'] = old


def test_formula_refused():
    r = _run({'m_paramId': EID(500), 'm_oExpression': {'obj': {'m_binaryOperator': 3}}, 'm_reporting': 0})
    assert r.startswith('refused') and 'formula' in r, r


def test_reporting_refused():
    r = _run({'m_paramId': EID(500), 'm_oExpression': None, 'm_reporting': 1})
    assert r.startswith('refused') and 'REPORTING' in r, r


def test_plain_and_absent_pass():
    assert _run({'m_paramId': EID(500), 'm_oExpression': None, 'm_reporting': 0}) == 'accepted'
    assert _run({'m_paramId': EID(501), 'm_oExpression': {'x': 1}, 'm_reporting': 1}) == 'accepted'
    assert _run(None) == 'accepted'


def test_instance_set_num_formula_refused():
    """c4x-opusyears 175: set_num on an instance's FAMILY parameter (positive pid) driven by a formula is refused too"""
    m = types.ModuleType('rvt_xcache'); m.get_x_ro = lambda src: {'recs': _recs({'m_paramId': EID(500), 'm_oExpression': {'obj': {'m_function': 13}}, 'm_reporting': 0})}
    old = sys.modules.get('rvt_xcache'); sys.modules['rvt_xcache'] = m; orp = edit._resolve_pid; edit._resolve_pid = lambda ed, o: 500
    ed = types.SimpleNamespace(src=os.devnull, g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: (None, None, {'class': 'FamilyInstance'}, []))))
    try:
        try: edit._set_num_by_pid(ed, {'op': 'set_num', 'eid': 9, 'pid': 500, 'param': 'Width', 'value': 1.0, 'kind': 'Double'}); r = 'accepted'
        except Exception as e: r = '%s: %s' % (type(e).__name__, e)
        assert 'formula' in r, r
    finally:
        edit._resolve_pid = orp
        if old is None: sys.modules.pop('rvt_xcache', None)
        else: sys.modules['rvt_xcache'] = old


def test_nested_assembly_family_param_refused():
    """c4x-opusyears 179: family-parameter set_num on a nesting parent (593281-like) or its shared sub-instance is refused; a plain instance passes"""
    recs = _recs(None)
    recs[(10, 'FamilyInstance')] = {'fields': {'m_superInstanceId': EID(4294967295)}}
    recs[(11, 'FamilyInstance')] = {'fields': {'m_superInstanceId': EID(10)}}
    recs[(12, 'FamilyInstance')] = {'fields': {'m_superInstanceId': EID(4294967295)}}
    for eid, ok in ((10, False), (11, False), (12, True)):
        try: edit._refuse_nested_family_param(recs, eid, 500); r = True
        except edit.EditError: r = False
        assert r == ok, (eid, r)


def test_instance_set_string_formula_refused():
    """c4x-opusyears 180: set_string (AString by pid) on a formula-driven FAMILY text parameter is refused"""
    m = types.ModuleType('rvt_xcache'); m.get_x_ro = lambda src: {'recs': _recs({'m_paramId': EID(500), 'm_oExpression': {'obj': {'m_function': 2}}, 'm_reporting': 0})}
    old = sys.modules.get('rvt_xcache'); sys.modules['rvt_xcache'] = m; orp = edit._resolve_pid; edit._resolve_pid = lambda ed, o: 500
    ed = types.SimpleNamespace(src=os.devnull, g=types.SimpleNamespace(e=types.SimpleNamespace(trace=lambda e: (None, None, {'class': 'FamilyInstance'}, []))))
    try:
        try: edit._set_string_by_pid(ed, {'op': 'set_string', 'eid': 9, 'pid': 500, 'param': 'Label', 'value': 'x', 'kind': 'AString'}); r = 'accepted'
        except Exception as e: r = '%s: %s' % (type(e).__name__, e)
        assert 'formula' in r, r
    finally:
        edit._resolve_pid = orp
        if old is None: sys.modules.pop('rvt_xcache', None)
        else: sys.modules['rvt_xcache'] = old


def test_param_read_by_other_formula_refused():
    """c4x-opusyears 183: Autodesk 2024 template shape (family 113465: param 10098 = f(10092, 10093)): writing 10092 is refused"""
    ex = {'obj': {'m_binaryOperator': 3, 'm_pLeftSubexpression': {'obj': {'m_paramId': EID(500)}}, 'm_pRightSubexpression': {'obj': {'m_paramId': EID(502)}}}}
    r = _run({'m_paramId': EID(600), 'm_oExpression': ex, 'm_reporting': 0})
    assert r.startswith('refused') and 'read by the formula' in r, r
