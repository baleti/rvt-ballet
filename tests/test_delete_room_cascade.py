"""# RVT_TEST_TIMEOUT=1800. c3x-opusmoves 2026-11-22: room delete reproduces Revit's own cascade (Revit-made witness c1xdel_room583143, Structural 2024,
the only room on its level): removed ids = room + RoomTag + LevelRoomPlan, and the plan holder AreaSchemePlanTopologies 4909 loses that level's 73-byte
PlanTopology entry (count -1) so its record body is byte-identical to the one Revit wrote. Fails without the change (tagged rooms were refused).
Local Revit-made pair from an Autodesk sample; skip when absent."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
D = os.path.expanduser(os.environ.get('RDC_DIR', '~/c2x-diff/c1xdel_room583143'))
if not os.path.exists(D + '/base.rvt'): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1', RVTBALLET_DELETE_ROOM_CASCADE='1')
from rvtballet import edit
import wledit
def body(path, eid):
    ed = wledit.Editor(path)
    for pn, i, r, log, q in ed.m.find(eid): return bytes(ed.m.parts[pn]['joined'][i:q])
buf = open(D + '/base.rvt', 'rb').read()
r = edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': 583143})])
out = tempfile.mkdtemp() + '/o.rvt'; open(out, 'wb').write(r[0])
assert sorted(r[1]) == [582607, 583143, 583144], r[1]
a, b = body(out, 4909), body(D + '/after.rvt', 4909)
assert a is not None and b is not None and len(a) == len(b) == 625 and a[4:] == b[4:], 'holder record differs from Revit (len %s vs %s)' % (len(a or b''), len(b or b''))
print('OK room delete = Revit cascade (3 ids, holder body identical)')
