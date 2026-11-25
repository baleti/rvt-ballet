"""judge1 verdict (c4x-opusadds 2026-11-25): an ADD whose new id lies inside the control's load-time generated block (ids Revit makes at
open, all with one generic hash, not stored in the file) must FAIL when the output still shows the generic hash at that id (Revit dropped
the element and did not shift the block): before the fix this was a PASS (no diff). A real add (the id now holds a real element, block
shifted up) still PASSES, and an API-invisible declared record (absent from the output) is not a drop."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J
G = 'genhash0'
def dump(eh):
    return {'raw_ok': True, 'opened': True, 'eh': dict(eh), 'bboxnull': 0, 'dialogs': [], 'failures': [], 'cmp': 'ok', 'err': '', 'par': {}, 'loc': {}}
def main():
    base = {1: 'a', 2: 'b', 10: G, 11: G, 12: G, 13: G}
    q = lambda *a: None
    code, why = J.verdict(dump(base), dump(base), [], {10, 11}, emit=q)          # dropped: ids 10/11 still generic, no diff
    assert code == 1 and 'silently dropped' in why, (code, why)
    out = {1: 'a', 2: 'b', 10: 'sheet', 12: G, 13: G, 14: G, 15: G}              # added 10 (11 API-invisible), block shifted by 2
    code, why = J.verdict(dump(base), dump(out), [], {10, 11}, emit=q)
    assert code == 0, (code, why)
    print('ok')
if __name__ == '__main__':
    main()
