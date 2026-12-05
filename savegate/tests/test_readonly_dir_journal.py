"""(35) document in a 0555 directory: SAVE! refuses cleanly, original intact, nothing left. (36) unwritable journal dir: save must not corrupt (refuse or proceed), original old-or-new. Synthetic, POSIX non-root."""
import os, sys, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

pytestmark = pytest.mark.skipif(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), reason='needs POSIX non-root')
CFG = lambda: sg.Config(allow_overwrite=True, require_gate=False)

def test_readonly_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    d = tmp_path / 'ro'; d.mkdir(); f = d / 'a.bin'; f.write_bytes(b'orig'); d.chmod(0o555)
    try:
        with sg.open_doc(str(f), RawAdapter(), CFG()) as doc:
            with pytest.raises(sg.SaveError): sg.save(doc, b'new', {'modified': ['file']})
        assert f.read_bytes() == b'orig' and sorted(os.listdir(d)) == ['a.bin']
    finally: d.chmod(0o755)

def test_journal_unwritable(tmp_path, monkeypatch):
    j = tmp_path / 'j'; j.mkdir(); j.chmod(0o555)
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(j))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    try:
        try:
            with sg.open_doc(str(f), RawAdapter(), CFG()) as doc: sg.save(doc, b'new', {'modified': ['file']})
        except (sg.SaveError, PermissionError): pass    # refused before any write (raw PermissionError today, not a SaveError: callers must catch OSError too)
        assert f.read_bytes() == b'orig'
        assert not [n for n in os.listdir(tmp_path) if n.endswith('.sgtmp')]
    finally: j.chmod(0o755)
