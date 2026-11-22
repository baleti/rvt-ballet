"""judge1 verdict: a pure delete case (all expectations 'absent') whose allowed list holds ids the control's Revit view never listed
must not be judged as an ADD with 'silently dropped' new elements (2026 sheet/schedule/view delete false FAILs). An ADD case keeps the rule."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def dump(eh, loc=None):
    return {'raw_ok': True, 'opened': True, 'eh': dict(eh), 'bboxnull': 0, 'dialogs': [], 'failures': [], 'cmp': 'ok', 'err': '', 'par': {}, 'loc': dict(loc or {})}

def main():
    c = dump({1: 'a', 2: 'b', 10: 'sheet', 11: 'vp'}, {10: 'present', 1: 'p'}); o = dump({1: 'a', 2: 'b'}, {10: None, 1: 'p'})
    allowed = {10, 11, 12}      # 12: an internal ElemTable row removed with the sheet, never in Revit's element list
    code, why = J.verdict(c, o, [{'kind': 'absent', 'eid': 10}], allowed, emit=lambda *a: None)
    assert code == 0, why
    # an ADD case (an 'at' expectation) keeps the rule: allowed id 12 absent from the control must be present in the output
    L = {1: {'loc': [0.0, 0.0, 0.0]}}
    code, why = J.verdict(dump({1: 'a'}, L), dump({1: 'a'}, L), [{'kind': 'at', 'eid': 1, 'pos': [0, 0, 0]}], {12}, emit=lambda *a: None)
    assert code == 1 and why.startswith('ADD'), (code, why)
    # allowed id 0 (an empty allowed field written as '0') is never an expected new element
    code, why = J.verdict(dump({1: 'a'}, L), dump({1: 'a'}, L), [{'kind': 'at', 'eid': 1, 'pos': [0, 0, 0]}], {0}, emit=lambda *a: None)
    assert code == 0, (code, why)
    print('ok')

if __name__ == '__main__':
    main()
