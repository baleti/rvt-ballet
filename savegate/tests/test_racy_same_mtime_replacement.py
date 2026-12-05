"""An outside writer replaces the file with other bytes of the SAME size and (coarse kernel timestamp) the SAME mtime, shortly after it was loaded: the cheap re-stat check used after the backup must still see it (recent mtime is hashed, git's racy rule). Fails without the racy rule in guard.check_unchanged. Replaces the flaky external-edit timing of test_external_edit_inside_commit."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import guard
from savegate.errors import Conflict

def test_same_size_same_mtime_recent(tmp_path):
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig' * 5000); fp = guard.fingerprint(str(f)) if hasattr(guard, 'fingerprint') else None
    assert fp is not None
    st = os.stat(f); o = b'orig' * 5000; ext = o[:50] + b'EXTERNAL' + o[58:]
    assert len(ext) == st.st_size
    g = tmp_path / 'b.tmp'; g.write_bytes(ext); os.utime(g, ns=(st.st_atime_ns, st.st_mtime_ns)); os.replace(g, f)      # new inode, same size, same mtime_ns
    with pytest.raises(Conflict): guard.check_unchanged(str(f), fp, rehash=False)

def test_old_file_unchanged_skips_hash(tmp_path):
    f = tmp_path / 'c.bin'; f.write_bytes(b'x' * 100); old = 1_500_000_000 * 10 ** 9; os.utime(f, ns=(old, old)); fp = guard.fingerprint(str(f))
    guard.check_unchanged(str(f), fp, rehash=False)      # old mtime, nothing changed: no error (and the cheap path is kept)
