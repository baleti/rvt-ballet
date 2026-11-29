"""c4x-opusyears 177: _refuse_edit_of_deleted refused edits ON an element queued for deletion, but not edits pointing AT one (change_type
type_eid, set_type_material / set_type_eid target), nor a delete of an element an earlier queued op points at. Both orders now refused at
queue time. Synthetic, no model. Fails without the fix."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import save, edit
R = save._refuse_edit_of_deleted


def _refused(prior, new):
    try: R(prior, new); return False
    except edit.EditError: return True


def test_point_at_deleted_refused():
    assert _refused([{'op': 'delete', 'eid': 751}], [{'op': 'set_type_material', 'eid': 378, 'target': 751}])
    assert _refused([{'op': 'delete', 'eid': 90}], [{'op': 'change_type', 'eid': 5, 'type_eid': 90}])


def test_delete_of_pointed_target_refused():
    assert _refused([{'op': 'set_type_eid', 'eid': 378, 'pid': 3, 'target': 751}], [{'op': 'delete', 'eid': 751}])
    assert _refused([], [{'op': 'change_type', 'eid': 5, 'type_eid': 90}, {'op': 'delete', 'eid': 90}])


def test_unrelated_pass():
    R([{'op': 'delete', 'eid': 1}], [{'op': 'set_type_material', 'eid': 378, 'target': 751}, {'op': 'delete', 'eid': 2}])
