"""# RVT_TEST_TIMEOUT=2400. Level delete: every survivor whose header parent lists (ElementParents m_deletion/m_regenOnly/m_appearanceParents) name a
removed id gets Revit's rewrite, the list minus the removed ids (Revit-made twins opm_lvldel26 = level 5855 with its plan view cascade, and
opm_lvldel26_5943 = bare level; Construction 2026 template, Revit API delete in the offline VM). Checks: our survivor headers are byte-equal to Revit's,
and tools/rvt_survivor_parents.py finds no survivor naming a removed id. Fails without the rewrite (27 of 27 earlier level-delete outputs kept the
removed ids; Revit deletes such children on load) and without the list-bytes fix in rvt_survivor_parents/rvtedit.dependents (the decoder's logged
value is cut at 60 chars, so a level 10th in view 4664's list was invisible). Local twins only; skip when absent."""
import os, sys, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, 'tools'))
T = os.path.expanduser(os.environ.get('LVLDEL_TWINS', '~/c2x-diff/'))
CASES = [('opm_lvldel26', 5855, 6), ('opm_lvldel26_5943', 5943, 19)]      # (twin, level, survivors whose header lists Revit rewrote)
if not all(os.path.exists(T + c + '/after.rte') for c, _, _ in CASES): print('skip'); sys.exit(0)
for k in ('RVTBALLET_DELETE_ANY',): os.environ.pop(k, None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_DELETE_LEVEL_CASCADE='1', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ORPHANS='1')
from rvtballet import edit
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen, rvt_survivor_parents as SP
bad = []
for c, lv, n in CASES:
    D = T + c + '/'
    try: out, gone = edit.apply_full(open(D + 'base.rte', 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': lv})])
    except (edit.EditError, NotImplementedError) as x: bad.append((c, 'refused', str(x)[:200])); continue
    o = tempfile.mktemp(suffix='.rte', prefix='lvlhdr-'); open(o, 'wb').write(out)
    gB, gA, gO = rvtgen.Gen(D + 'base.rte'), rvtgen.Gen(D + 'after.rte'), rvtgen.Gen(o)
    alive = set(gA.e.m.ids)
    rev = {s for s, _, _ in SP.header_hits(gB, sorted(gone), alive)}      # survivors whose base header names a removed id
    if len(rev) != n: bad.append((c, 'survivors named in base headers', len(rev), 'expected', n))
    for s in sorted(rev):
        a, b = bytes(gA.template(s)['hdr']), bytes(gO.template(s)['hdr'])
        if a != b: bad.append((c, s, 'header differs from Revit', len(a), len(b)))
    left = SP.check(D + 'base.rte', o)[1]
    if left: bad.append((c, 'survivors still naming removed ids', left[:4]))
    os.remove(o)
if bad: print('FAIL', bad); sys.exit(1)
print('OK level delete survivor headers == Revit twins (5855: 6, 5943: 19), no survivor names a removed id')
