"""# RVT_TEST_TIMEOUT=1800. Level delete survivor rules A/B/C (tools/rvt_level_delete_rules.py) reproduce Revit's own records byte for byte (header stamp
bytes 0-1 and 12-16 excluded) on the Revit-made twin opm_lvldel26 (Construction 2026 template, level 5855 deleted in the Revit VM). Local twin only; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools'))
D = os.path.expanduser(os.environ.get('LVLDEL_TWIN', '~/c2x-diff/opm_lvldel26/'))
if not os.path.exists(D + 'base.rte'): print('skip'); sys.exit(0)
import rvt_level_delete_rules as L
A = L.rvtgen.Gen(D + 'base.rte'); B = L.rvtgen.Gen(D + 'after.rte'); bad = []
cases = [(e, L.rule_a_spans(A, e, 5855)) for e in (2309, 2346, 2358, 2370)]
cases += [(4664, L.rule_b_spans(A, 4664, 5855, 355, {5855: -0.9842519685039368, 355: 0.0})), (11872, L.rule_c_spans(A, 11872, 5855))]
for e, (rec, ed) in cases:
    ours = L.apply(rec, ed); rv = bytes(B.template(e)['rec'])
    d = [i for i in range(max(len(ours), len(rv))) if i >= min(len(ours), len(rv)) or ours[i] != rv[i]]
    if [i for i in d if i not in (0, 1, 12, 13, 14, 15, 16)]: bad.append((e, len(ours), len(rv), d[:10]))
if bad: print('FAIL', bad); sys.exit(1)
print('OK 6 survivor records equal Revit (A x4, B, C)')
