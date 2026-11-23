"""# RVT_TEST_TIMEOUT=900. rvt_parents_check (the ADD gate of rvt_add_clone / rvt_aw_auto) reads header parent lists from their bytes. It used to
parse the decoder's logged value, which is cut at 60 characters, so a dangling or unsorted parent past the 5th or 6th entry passed. Autodesk
Construction 2026 template, plan view 4664 (deletion list of 15 ids): with its LAST deletion parent treated as missing, the check must report it.
Fails without the fix. Skip when the sample is absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools'))
F = os.path.expanduser(os.environ.get('CONSTR26', '~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte'))
if not os.path.exists(F): print('skip'); sys.exit(0)
import rvt_parents_check as PC, rvtgen
g = rvtgen.Gen(F); T = g.template(4664); ids = set(g.e.m.ids)
ok = PC.list_problems(T, 4664, ids, g.W)
if ok: print('FAIL untouched Revit header reported:', ok[:3]); sys.exit(1)
o, e = [(o, e) for n, o, e, v in T['hlog'] if n == 'ElementParents.m_deletion'][0]
lst = PC.list_bytes(T['hdr'], o, e, g.W)
if not lst or len(lst) < 8: print('FAIL expected a long deletion list, got', lst); sys.exit(1)
bad = PC.list_problems(T, 4664, ids - {lst[-1]}, g.W)
if not any('parent %d does not exist' % lst[-1] in r for _, r in bad): print('FAIL missing last parent %d (entry %d of %d) not reported: %s' % (lst[-1], len(lst), len(lst), bad)); sys.exit(1)
print('OK parents check sees entry %d of %d (id %d) of view 4664' % (len(lst), len(lst), lst[-1]))
