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
