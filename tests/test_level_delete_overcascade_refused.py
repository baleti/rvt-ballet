"""# RVT_TEST_TIMEOUT=2400. Level delete must not cascade past the level's own view set. Autodesk Technical school 2021 sample, level 3388:
the header deletion lists of plan view 3390 lead the cascade into Family 3378, 13 FamilySymbols, FontElems, GStyleElems, a PenWidthTableElem and
DimensionStyles (174 ids). That output was CorruptModelException in the Revit 2021/2022 VM (j46), and Revit's own Delete of 3388 throws
'One or more of the elementIds cannot be deleted' (twin j58). Before the class limit (c2x-opusmoves 2026-11-27) it was accepted with 174 ids
(research flags); now it is refused with nothing changed. Control: the 2021 Construction template level 5877 (VM PASS j54/j57) still
removes exactly its 10 ids. Skipped when the samples are absent."""
import os, sys, glob, hashlib
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
T = os.path.expanduser('~/rvt-research/corpus/2021/27_Technical_school-current_m.rvt')
C = glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*Construction-DefaultMetric.rte'))
if not (os.path.exists(T) and C): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_PRE2024_OPS='1',
                  RVTBALLET_LEVEL_DELETE_ANY_4B='1', RVTBALLET_DELETE_ANY='1', RVT_CORE_NOCACHE='1')
from rvtballet import edit
bad = []
h0 = hashlib.sha256(open(T, 'rb').read()).hexdigest()
try:
    out, gone = edit.apply_full(open(T, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 3388})])
    bad.append(('Technical 3388 accepted', len(gone)))
except edit.EditError as x:
    if 'through header deletion lists' not in str(x) or 'nothing changed' not in str(x): bad.append(('wrong refusal', str(x)[:300]))
if hashlib.sha256(open(T, 'rb').read()).hexdigest() != h0: bad.append('original changed')
try:
    out, gone = edit.apply_full(open(C[0], 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 5877})])
    if len(gone) != 10: bad.append(('template 5877 removed', len(gone)))
except edit.EditError as x: bad.append(('template 5877 refused', str(x)[:300]))
if bad: print('FAIL', bad); sys.exit(1)
print('OK level 3388 over-cascade refused (Family/types/styles), original unchanged; template 5877 still removes its 10 ids')
