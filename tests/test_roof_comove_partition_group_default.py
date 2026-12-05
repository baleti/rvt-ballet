"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 163: the default roof co-move (2024-2026, q151) moves the one hosted instance with the
roof. edit._comove_guard must refuse when that instance lives in ANOTHER PARTITION than the roof (workshared files keep worksets in
separate partitions; the rule is witnessed only within one) or is a GROUP/ARRAY MEMBER. No Revit-made co-move base has either, so both
facts are SIMULATED inside the guard call (the guard code itself runs unchanged): the partition by giving the hosted instance's trace a
different partition number, the group by answering GroupMembership.m_groupId with a group id. Control: unsimulated default move accepted.
Skips when the local twin base (Revit-made glazing roof on an Autodesk 2024 template, kept local) is absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_ROOF_COMOVE', 'RVTBALLET_MOVE_ANY'): os.environ.pop(k, None)
from rvtballet import edit
B = os.path.expanduser('~/c2x-diff/c2rfy24/after.rte')
ROOF, INST = 743455, 743470
if not os.path.isfile(B): print('skip'); sys.exit(0)
buf = open(B, 'rb').read(); h = hashlib.sha256(buf).hexdigest()


def run():
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': ROOF, 'dx': 1.0})]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(B, 'rb').read()).hexdigest() == h, 'source changed'
    return r


r = run(); assert r is None, 'control: default roof co-move no longer accepted: %r' % r; print('OK control accepted')
g0 = edit._comove_guard


def other_partition(ed, host, hh):
    t0 = ed.g.e.trace
    def tr(e, *a, **k):
        t = t0(e, *a, **k)
        return ((t[0] + '#other') if isinstance(t[0], str) else t[0] + 1,) + tuple(t[1:]) if e == hh else t      # partition ids are names (str)
    ed.g.e.trace = tr
    try: return g0(ed, host, hh)
    finally: ed.g.e.trace = t0


edit._comove_guard = other_partition
try: r = run()
finally: edit._comove_guard = g0
assert r and 'another partition' in r and str(INST) in r, 'ESCAPE: hosted instance in another partition co-moved: %r' % r
print('OK partition refused:', r[:120])

f0 = edit._field64
edit._field64 = lambda ed, e, name, *a, **k: 999001 if (e == INST and name == 'GroupMembership.m_groupId') else f0(ed, e, name, *a, **k)
try: r = run()
finally: edit._field64 = f0
assert r and 'member of group' in r and str(INST) in r, 'ESCAPE: grouped hosted instance co-moved: %r' % r
print('OK group refused:', r[:120]); print('pass')
