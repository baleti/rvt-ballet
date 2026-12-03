"""# RVT_TEST_TIMEOUT=3600. c2x-opusmoves queue 75: a column whose top (or base) is attached to a roof/floor/beam (Revit
ColumnAttachment.AddColumnAttachment) stores an attachment cell in FamilyInstance.m_cellList: m_targetId (the host), m_baseOrTop,
m_cutStyle, m_attachOffset, its own copy of the instance origin (m_instOrigin) and an extent bbox; Revit re-extends the column to the host
surface at a new position. Revit-made twin pair on the Autodesk 2024 Construction template (tools/rvt_diff_vm.py):
  c2colC24 = addcol:5:7;addroof:-20:-20:20:20      (free column 301553 under roof 301556: control, move must stay ACCEPTED)
  c2colD24 = c2colC24 + attachcoltop:last          (column top attached to the roof: move/rotate must be REFUSED)
Before the fix the edit layer and product membership accepted the move of the attached column (cell origin and extent left stale).
Fix: edit._col_attach_refuse. q75b: deleting the roof (opt-in delete) was accepted on the witness with the column still naming it
(the roof delete path did not run _dangling_net); fix edit._attach_net (control roof delete not refused for an attachment; q115 net refuses it for its sketch dimensions). Skipped when the twin files are absent (they are built locally from the Autodesk template)."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY',): os.environ.pop(k, None)
from rvtballet import edit
D = os.path.expanduser(os.environ.get('CA_DIR', '~/c2x-diff'))
CTRL, WIT, ELEM = D + '/c2colC24/after.rte', D + '/c2colD24/after.rte', 301553
if not (os.path.exists(CTRL) and os.path.exists(WIT)): print('skip'); sys.exit(0)

def run(f, op):
    buf = open(f, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
    try: edit.apply_full(buf, [edit.validate_op(op)]); r = None
    except (edit.EditError, NotImplementedError) as x: r = str(x)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h, 'source changed'
    return r

mv = {'op': 'move', 'eid': ELEM, 'dx': 1.0}
r = run(CTRL, mv)
assert r is None, 'over-refusal: free column move refused on the control: %r' % r
print('OK control move accepted')
for op in (mv, {'op': 'rotate', 'eid': ELEM, 'deg': 90}):
    r = run(WIT, op)
    assert r and 'ColumnAttachment' in r, 'ESCAPE: %s of roof-attached column %d accepted or refused for another reason: %r' % (op['op'], ELEM, r)
    print('OK %s refused:' % op['op'], r[:150])
os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
dl = {'op': 'delete', 'eid': 301556}
r = run(CTRL, dl)      # q115: the control roof delete is refused by the dangling net (10 sketch dimensions + a hosted curtain panel keep naming it), never for a column attachment
assert r is None or 'ColumnAttachment' not in r, 'over-refusal: roof delete refused for a column attachment on the control: %r' % r
print('OK control roof delete not refused for an attachment:', (r or 'accepted')[:120])
r = run(WIT, dl)
assert r and 'ColumnAttachment' in r, 'ESCAPE: delete of the roof a column is attached to accepted or refused for another reason: %r' % r
print('OK roof delete refused:', r[:150])
print('pass')
