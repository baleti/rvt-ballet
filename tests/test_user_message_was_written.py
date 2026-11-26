"""470: a DiskError that says the file WAS written (save_as read-back failed after the rename) must not get 'the model file was not touched' appended."""
from rvtballet import save
class DiskError(Exception): pass
def test_was_written_not_called_untouched():
    m = save.user_message(DiskError("the file /x/b.rvt WAS written but could not be read back to verify it ([Errno 5] Input/output error); check it before use"), 507)
    assert "not touched" not in m and "WAS written" in m
