"""another process holds the file open for writing and keeps writing after SAVE!: the saved file must be exactly our bytes (the late writes land on the replaced inode, never in the new file). POSIX only. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

@pytest.mark.skipif(os.name == 'nt', reason='Windows refuses the replace while open: other tests cover that')
def test_late_writes_do_not_enter_new_file(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'orig-orig')
    other = open(p, 'r+b')
    try:
        with sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
            sg.save(d, b'ours', {'modified': ['file']})
        other.seek(0); other.write(b'LATE'); other.flush(); os.fsync(other.fileno())
    finally: other.close()
    assert p.read_bytes() == b'ours'
