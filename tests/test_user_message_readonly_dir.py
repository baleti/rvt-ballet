"""478: read-only folder refusal is worded for the user."""
from rvtballet import save
class DiskError(Exception): pass
def test_ro_dir_text():
    m = save.user_message(DiskError("cannot create lock file /x/.a.rvt.savegate-lock: [Errno 13] Permission denied: '/x/.a.rvt.savegate-lock'"), 507)
    assert "read-only" in m and "SAVE AS" in m and "lock file /x" not in m
