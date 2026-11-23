"""# RVT_TEST_TIMEOUT=1200. Level delete rule D on VIEW-OWNED SunAndShadowSettings: Revit twin opm_lvldel26_355 (Construction 2026 template, level 355)
rewrites 15 sun settings; the 13 with m_ownerDBViewId set also get Element.m_designOptionId -1 -> -4, the 2 free ones only m_idLevel -> -1. rule_d_spans
applied to the base records equals Revit's after records (header stamp aside) for all 15. Fails without the owned branch (13 records differ by the -4).
Local twin only; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [R, os.path.join(R, 'tools')]
D = os.path.expanduser('~/c2x-diff/opm_lvldel26_355/')
if not os.path.exists(D + 'after.rte'): print('skip'); sys.exit(0)
import rvt_level_delete_rules as LR, rvtgen
gB, gA = rvtgen.Gen(D + 'base.rte'), rvtgen.Gen(D + 'after.rte')
S = [35258, 36774] + list(range(85442, 85448)) + [85449, 85450, 85451] + list(range(90841, 90846)); bad = []
for e in S:
    rec, ed = LR.rule_d_spans(gB, e, 355); a = LR.apply(rec, ed); b = bytes(gA.template(e)['rec'])
    d = [i for i in range(max(len(a), len(b))) if i >= min(len(a), len(b)) or a[i] != b[i]]
    if [i for i in d if i not in (0, 1, 12, 13, 14, 15, 16)]: bad.append((e, d[:6]))
if bad: print('FAIL', bad); sys.exit(1)
print('OK rule D == Revit on 15 sun settings of level 355 (13 view-owned with designOption -4, 2 free)')
