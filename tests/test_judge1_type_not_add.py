"""judge1.verdict: an edited ELEMENT TYPE is not in the element hash dump (EH), so 'allowed id absent from the control' read it as an ADD
that Revit dropped (2021 rst_basic, Width Factor on text type 147289: readback exact, 0 differing, verdict FAIL). The control's own readback
proves the id existed before the edit. A real dropped ADD (absent from control dump AND control readback, absent from output) must still FAIL."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def _dump(eh, par):
    return {'raw_ok': True, 'opened': True, 'eh': dict(eh), 'ec': {}, 'bboxnull': 0, 'dialogs': [], 'failures': [], 'cmp': 'ok', 'err': '',
            'par': par, 'loc': {}, 'volatile': set()}

EH = {10: 'a', 11: 'b', 12: 'c'}
EXP = [{'kind': 'param', 'eid': 99, 'name': 'Width Factor', 'type': 'Double', 'value': 1.5}]

def test_type_param_edit_passes():
    c = _dump(EH, {(99, 'Width Factor'): ('Double', '1', None, '1', None)})
    o = _dump(EH, {(99, 'Width Factor'): ('Double', '1.5', None, '1.5', None)})
    code, why = J.verdict(c, o, EXP, {99}, emit=lambda *a: None)
    assert code == 0, why

def test_dropped_add_still_fails():
    c = _dump(EH, {}); o = _dump(EH, {})
    code, why = J.verdict(c, o, [], {77}, emit=lambda *a: None)
    assert code == 1 and why.startswith('ADD:'), why

if __name__ == '__main__':
    for k, v in list(globals().items()):
        if k.startswith('test_'): v(); print('PASS', k)
