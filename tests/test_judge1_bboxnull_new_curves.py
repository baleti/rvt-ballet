"""judge1 verdict: an ADD whose new sketch curves have a null bounding box (Revit 2022 Floor.Create: 5 ModelLines, BBOXNULL 360 -> 365
in Revit's own witness) must not FAIL the null-bbox count rule when the increase is fully explained by declared new curve elements
present in the output. A larger increase, a decrease, undeclared or non-curve new ids keep the FAIL. Synthetic dumps only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def dump(eh, ec, bbn):
    return {'raw_ok': True, 'opened': True, 'eh': dict(eh), 'ec': dict(ec), 'bboxnull': bbn, 'dialogs': [], 'failures': [], 'cmp': ('0', '0'),
            'err': '', 'par': {}, 'loc': {}, 'volatile': set(), 'ed': {}}

def main():
    q = lambda *a: None
    base = {1: 'a', 2: 'b'}; bec = {1: 'Wall/Walls/W', 2: 'DetailLine/Lines/L'}
    new = {100: 'f', 101: 's', 102: 'l1', 103: 'l2'}
    nec = {100: 'Floor/Floors/F', 101: 'Sketch//Sketch', 102: 'ModelLine/<Sketch>/Model_Lines', 103: 'ModelLine/<Sketch>/Model_Lines'}
    c = dump(base, bec, 10)
    o = dump({**base, **new}, {**bec, **nec}, 12)
    code, why = J.verdict(c, o, [], set(new), emit=q); assert code == 0, why                        # +2 = the 2 new ModelLines
    o3 = dump({**base, **new}, {**bec, **nec}, 13)
    code, why = J.verdict(c, o3, [], set(new), emit=q); assert code == 1 and 'null bounding box' in why, why   # +3 > 2 new curves
    od = dump({**base, **new}, {**bec, **nec}, 9)
    code, why = J.verdict(c, od, [], set(new), emit=q); assert code == 1 and 'null bounding box' in why, why   # decrease
    onc = dump({**base, **new}, {**bec, 100: 'Floor/Floors/F', 101: 'Sketch//Sketch', 102: 'Floor/Floors/F', 103: 'Sketch//Sketch'}, 12)
    code, why = J.verdict(c, onc, [], set(new), emit=q); assert code == 1 and 'null bounding box' in why, why   # new ids are not curves
    code, why = J.verdict(c, o, [], {100, 101}, emit=q); assert code == 1, why                       # curves not declared
    print('ok')

if __name__ == '__main__':
    main()
