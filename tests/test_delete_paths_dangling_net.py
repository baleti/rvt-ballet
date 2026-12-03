"""# RVT_TEST_TIMEOUT=1800. c2x-opusmoves queue 115 (ESCAPE, opt-in delete): the floor / footprint-roof / sheet delete paths of
edit._delete returned without running _dangling_net (they rewrite some survivors themselves), so a surviving record whose fields still
name an element of the delete set was accepted unless that path had its own special refusal. The product save gate does not catch it:
its delete readback compares API parameters only and ignores a reference the survivor already held before the edit.
Witness: Revit-made c2colC24 (Autodesk 2024 Construction template + column 301553 + roof 301556, tools/rvt_diff_vm.py
addcol:5:7;addroof:-20:-20:20:20). Before the fix the roof delete was ACCEPTED (7 ids: roof, sketch, plane, 4 curves) and the output had
30 new dangling references (tools/rvt_dangling_out.py) in 11 survivors: 10 sketch LinearDimStrings 301561-301570 naming the removed
VarSketch/curves and Curtain Panels instance 301572 with m_hostId = the roof. Revit deletes those with the roof; the writer does not.
Fix: edit._path_net (column attachments, then _dangling_net without the records the path rewrote itself, edit._rewritten).
q117: Revit twin c2rfdel24 (Revit deletes the same roof) removed exactly 18 ids = our 7 + the 10 sketch dimensions + the curtain panel,
and changed no survivor; the roof cascade now takes them (sketch dims by m_groupId, instances hosted on the roof by m_hostId). Checked
both ways: followers off (RVTBALLET_ROOF_DEL_FOLLOWERS=0) -> the net refuses; default -> accepted with Revit's 18 ids, 0 new dangling.
Skipped when the twin file is absent (it is built locally from the Autodesk template)."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1', RVTBALLET_ENABLE_DELETE='1')
from rvtballet import edit
D = os.path.expanduser(os.environ.get('CA_DIR', '~/c2x-diff'))
F, ROOF = D + '/c2colC24/after.rte', 301556
if not os.path.exists(F): print('skip'); sys.exit(0)

TWIN = [301554, 301555, 301556, 301557, 301558, 301559, 301560, 301561, 301562, 301563, 301564, 301565, 301566, 301567, 301568, 301569, 301570, 301572]
buf = open(F, 'rb').read(); h = hashlib.sha256(buf).hexdigest()

def run():
    try: out, gone = edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': ROOF})]); r = None
    except (edit.EditError, NotImplementedError) as x: out, gone, r = None, None, str(x)
    assert hashlib.sha256(open(F, 'rb').read()).hexdigest() == h, 'source changed'
    return out, gone, r

os.environ['RVTBALLET_ROOF_DEL_FOLLOWERS'] = '0'
out, gone, r = run()
assert r and 'still name elements of its delete set' in r, 'ESCAPE: roof %d delete without its followers accepted (sketch dimensions and a hosted curtain panel keep naming it) or refused for another reason: %r' % (ROOF, r)
assert '11 surviving' in r and '301561' in r, r
print('OK net: roof delete without followers refused:', r[:160])
os.environ.pop('RVTBALLET_ROOF_DEL_FOLLOWERS')
out, gone, r = run()
assert r is None, 'roof delete with Revit\'s followers refused: %r' % r
assert sorted(int(x) for x in gone) == TWIN, 'removed set differs from the Revit twin c2rfdel24: %s' % sorted(gone)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')); import tempfile, rvt_dangling_out
fd, o = tempfile.mkstemp(suffix='.rte'); os.write(fd, out); os.close(fd)
try: nd = rvt_dangling_out.new_dangling(F, o)
finally: os.remove(o)
assert not nd, 'new dangling references in the output: %s' % nd[:5]
print('OK roof delete accepted = Revit twin (18 ids), 0 new dangling')
print('pass')
