"""RESTORE over a file that was edited outside since the last save: the current (foreign) bytes must be kept as a backup, the restored file equals the chosen backup byte for byte, and RESTORE again brings the foreign version back. Synthetic."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

def test_foreign_version_survives_restore(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'v0-original')
    cfg = sg.Config(allow_overwrite=True, require_gate=False)
    with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, b'v1-saved', {'modified': ['file']})
    f.write_bytes(b'v2-FOREIGN-edit-outside')                      # another program writes the file
    sg.restore(str(f), 0)                                          # newest backup = v0-original (taken before the save)
    assert f.read_bytes() == b'v0-original'
    kept = [open(p, 'rb').read() for _, p, _ in sg.list_backups(str(f))]
    assert b'v2-FOREIGN-edit-outside' in kept, 'the foreign version was lost by RESTORE'
    assert not [n for n in os.listdir(tmp_path) if n.endswith('.sgtmp')]
