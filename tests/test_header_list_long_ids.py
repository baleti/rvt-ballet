"""# RVT_TEST_TIMEOUT=1200. Header id lists are read from their bytes, not from the decoder's logged value (cut at 60 characters in rvt_decode.py,
so 'EID(n)' in str(value) misses ids past the 5th or 6th entry). Autodesk Construction 2026 template: plan view 4664's header deletion list names
level 5855 as its 10th entry. Checks rvtedit.Edit.dependents(5855), write-lab gen_cascade.dependents and tools/rvt_survivor_parents.header_hits all
see 4664. Fails without the fix (all three missed it: false PASS of the survivor check, incomplete delete cascades/guards). Skip when the sample is absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools'))
F = os.path.expanduser(os.environ.get('CONSTR26', '~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte'))
if not os.path.exists(F): print('skip'); sys.exit(0)
for p in ('~/rvt-research/edit-lab', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
import rvtedit, rvtgen, gen_cascade, rvt_survivor_parents as SP
bad = []
ed = rvtedit.Edit(F)
if 4664 not in ed.dependents(5855): bad.append('rvtedit.dependents(5855) misses 4664')
g = rvtgen.Gen(F)
if 4664 not in gen_cascade.dependents(g, 5855): bad.append('gen_cascade.dependents(5855) misses 4664')
alive = set(g.e.m.ids) - {5855}
if 4664 not in {s for s, _, _ in SP.header_hits(g, [5855], alive)}: bad.append('rvt_survivor_parents.header_hits misses 4664')
if bad: print('FAIL', bad); sys.exit(1)
print('OK long header id lists: 4664 found as a dependent of 5855 by all three readers')
