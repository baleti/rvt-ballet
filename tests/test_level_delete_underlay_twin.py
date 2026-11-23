"""# RVT_TEST_TIMEOUT=1200. Level delete rule E (plan view underlay on the deleted level): Revit twin opm_lvldel26_355 (Construction 2026, level 355)
rewrites view 2608 (underlay level 355): bottom/top -> +/-999999999.9999999, both underlay ids -> -1. rule_b_spans + rule_e_spans applied to the base
record equal Revit's (header stamp aside). Fails without rule E (the record keeps the underlay). Local twin only; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [R, os.path.join(R, 'tools')]
D = os.path.expanduser('~/c2x-diff/opm_lvldel26_355/')
if not os.path.exists(D + 'after.rte'): print('skip'); sys.exit(0)
import rvt_level_delete_rules as LR, rvtgen
gB, gA = rvtgen.Gen(D + 'base.rte'), rvtgen.Gen(D + 'after.rte')
rec, sb = LR.rule_b_spans(gB, 2608, 355, 2607, {355: 0.0, 2607: 13.123359580052492}); _, se = LR.rule_e_spans(gB, 2608, 355)
a = LR.apply(rec, sb + se); b = bytes(gA.template(2608)['rec'])
d = [i for i in range(max(len(a), len(b))) if i >= min(len(a), len(b)) or a[i] != b[i]]
d = [i for i in d if i not in (0, 1, 12, 13, 14, 15, 16)]
if d or not se: print('FAIL', len(se), d[:8]); sys.exit(1)
print('OK rule E: view 2608 underlay cleared == Revit (rule B spans %d, E spans %d)' % (len(sb), len(se)))
