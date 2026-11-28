"""c3x-opusdiag 2026-11-28: judge1's ADD check called a declared new element 'silently dropped' when no FilteredElementCollector lists it,
but some classes are API-hidden (VM cases65: Revit 2025's OWN Duplicate of a family text type 'failed'; cases66: GetElement(1763651)
read the type in Revit's twin and in our builds). A declared new id the output's by-id readback finds must count as present; an id no
readback sees stays a FAIL. Synthetic parse dicts, no VM."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import rvt_judge1 as J
def _doc(eh, par=None, loc=None):
    return {'raw_ok': True, 'eh': dict(eh), 'opened': True, 'bboxnull': 0, 'dialogs': [], 'failures': [], 'cmp': 0, 'err': '', 'par': par or {}, 'loc': loc or {}}
EH = {10: 'a', 11: 'b', 12: 'c'}
PAR = {(500, 'Type Name'): ('String', '(string, see utf16)', '54,65', '-', '2')}
def test_hidden_new_id_read_by_getelement_is_present():
    code, why = J.verdict(_doc(EH), _doc(EH, par=PAR), [], {500}, emit=lambda *a: None)
    assert code == 0, why
def test_new_id_seen_by_no_readback_still_fails():
    code, why = J.verdict(_doc(EH), _doc(EH), [], {500}, emit=lambda *a: None)
    assert code == 1 and 'ADD: expected new element' in why, why
import rvt_expect_check as X
def test_present_kind():
    orig = {'loc': X.parse_loc('RB 500 missing'), 'par': {}}; out = {'loc': X.parse_loc('RB 500 loc=noloc'), 'par': {}}
    assert X.evaluate([{'kind': 'present', 'eid': 500}], {'orig': orig, 'out': out}, emit=lambda *a: None) == (1, 0)
    assert X.evaluate([{'kind': 'present', 'eid': 500}], {'orig': out, 'out': out}, emit=lambda *a: None) == (0, 1)      # already there before: not an ADD
    assert X.evaluate([{'kind': 'present', 'eid': 500}], {'orig': orig, 'out': orig}, emit=lambda *a: None) == (0, 1)
def test_present_id_counts_for_add_check():
    code, why = J.verdict(_doc(EH), _doc(EH, loc=X.parse_loc('RB 500 loc=noloc')), [{'kind': 'present', 'eid': 500}], {500}, emit=lambda *a: None)
    assert code == 0, why
def test_getelement_missing_line_is_not_present():
    code, why = J.verdict(_doc(EH), _doc(EH, loc=X.parse_loc('RB 500 missing')), [], {500}, emit=lambda *a: None)
    assert code == 1 and 'ADD: expected new element' in why, why      # parse_loc maps a missing id to None: must not count as present
def test_declared_ids_are_probed_by_id():
    loc, _ = J.ids_for([], {500, 501, 0})
    assert loc == ['500', '501']
    assert J.ids_for([], set(range(1, 200)))[0] == []      # over the cap: not probed (delete cases list hundreds of internal rows)
def test_control_missing_line_keeps_add_check():
    # the control's probe of a new id prints 'RB 500 missing' (None): it must not count as 'existed before', else the ADD check is skipped
    ctl = _doc(EH, loc=X.parse_loc('RB 500 missing'))
    assert J.verdict(ctl, _doc(EH, loc=X.parse_loc('RB 500 missing')), [], {500}, emit=lambda *a: None)[0] == 1
    assert J.verdict(ctl, _doc(EH, loc=X.parse_loc('RB 500 loc=noloc')), [], {500}, emit=lambda *a: None)[0] == 0
