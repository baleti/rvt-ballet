"""judge1 verdict (c6x-opusfams 2026-11-25): a transplanted load .rfa reserves a whole id range, so Revit generates the control's top block of
load-time elements (one generic hash, contiguous ids, not stored in the file) ABOVE that range (Revit 2025 vendor HVAC X5: 67 ids 1544330..1544396
-> 1545150..1545216). Same-length relocation above every control/declared id is tolerated (was 'undeclared missing 58, new 67');
a shorter or longer run, an extra undeclared element, or a run not above the declared ids still FAIL; a dropped declared ADD still FAILS."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J
G = 'genhash0'
def dump(eh):
    return {'raw_ok': True, 'opened': True, 'eh': dict(eh), 'bboxnull': 0, 'dialogs': [], 'failures': [], 'cmp': 'ok', 'err': '', 'par': {}, 'loc': {}}
def main():
    q = lambda *a: None
    ctl = {1: 'a', 2: 'b', 10: G, 11: G, 12: G, 13: G, 14: G}
    allowed = {10, 20, 21}                                                   # 10 overwrites a generated id, 20/21 inside the reserved range
    good = {1: 'a', 2: 'b', 10: 'fam', 20: 'sym', 21: 'x', 31: G, 32: G, 33: G, 34: G, 35: G}
    code, why = J.verdict(dump(ctl), dump(good), [], allowed, emit=q); assert code == 0, (code, why)
    short = {k: v for k, v in good.items() if k != 35}                       # one generated element fewer
    assert J.verdict(dump(ctl), dump(short), [], allowed, emit=q)[0] == 1
    extra = dict(good); extra[25] = 'stray'                                  # undeclared real element
    assert J.verdict(dump(ctl), dump(extra), [], allowed, emit=q)[0] == 1
    low = {1: 'a', 2: 'b', 10: 'fam', 20: 'sym', 21: 'x', 15: G, 16: G, 17: G, 18: G, 19: G}   # run below the declared ids: not a relocation past a reserved range
    assert J.verdict(dump(ctl), dump(low), [], allowed, emit=q)[0] == 1
    dropped = {k: v for k, v in good.items() if k != 21}                     # declared ADD missing
    assert J.verdict(dump(ctl), dump(dropped), [], allowed, emit=q)[0] == 1
    print('ok')
if __name__ == '__main__':
    main()
