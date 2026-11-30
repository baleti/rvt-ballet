"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 65: a wall whose top is attached (Wall.AddAttachment) stores the attachment ONLY in its own
record (GeomGenerator 'm_ids': [EID(roof)]); the roof does not name the wall, so the target->attached map missed it and the rvtedit move of
the attached wall was ACCEPTED (Revit re-solves the top on a move, the byte move does not). Fails without edit._geom_derived (accepted),
passes with it (refused, nothing written); the same wall in the unattached base is still accepted.
Inputs: local Revit 2026 twin of Autodesk Facades 2026 (rvt_diff_vm addroof + attachtop:802667, kept local, skip when absent) and the
Autodesk Facades 2024 sample (25 walls whose m_ids name a RefPlane, checked on two)."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTEDIT_MOVE_WALL_TOUCH='1', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_ATTACH_CHECK'): os.environ.pop(k, None)
from rvtballet import edit
D = os.environ.get('WTA_DIR', os.path.expanduser('~/c2x-diff/c7attach26'))
F24 = os.path.expanduser('~/rvt-research/corpus/2024/46_Snowdon_Towers_Sample_Facades.rvt')
ran = 0


def move(f, eid):
    buf = open(f, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': eid, 'dx': 1.0})]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h, 'source changed'
    return r


if os.path.exists(os.path.join(D, 'after.rvt')):
    r = move(os.path.join(D, 'after.rvt'), 802667)
    assert r and 'derived from' in r and '1412803' in r, 'ESCAPE: top-attached wall 802667 move not refused by the derived-geometry rule: %r' % r
    print('OK attached refused:', r[:160])
    r = move(os.path.join(D, 'base.rvt'), 802667)
    assert r is None, 'unattached base wall 802667 now refused (over-refusal): %r' % r
    print('OK unattached base accepted'); ran += 1
if os.path.exists(F24):
    for w in (802882, 844895):
        r = move(F24, w)
        assert r and 'derived from' in r, 'Facades 2024 wall %d (m_ids -> RefPlane) not refused by the derived-geometry rule: %r' % (w, r)
        print('OK', w, r[:160])
    ran += 1
print('skip' if not ran else 'pass')
