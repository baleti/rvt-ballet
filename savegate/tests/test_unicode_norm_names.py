"""NFC and NFD spellings of one name are different files on Linux: a save of one never touches, backs up over, or restores from the other."""
import os, sys, unicodedata as ud
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

def test_nfc_nfd_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    d = tmp_path / 'w'; d.mkdir()
    a = d / ud.normalize('NFC', 'café.bin'); b = d / ud.normalize('NFD', 'café.bin')
    assert a.name != b.name
    a.write_bytes(b'A0'); b.write_bytes(b'B0')
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)
    with sg.open_doc(str(a), RawAdapter(), cfg) as doc: sg.save(doc, b'A1', {'modified': ['file']})
    assert b.read_bytes() == b'B0' and a.read_bytes() == b'A1'
    with sg.open_doc(str(b), RawAdapter(), cfg) as doc: sg.save(doc, b'B1', {'modified': ['file']})
    sg.restore(str(a)); assert a.read_bytes() == b'A0' and b.read_bytes() == b'B1'
    sg.restore(str(b)); assert b.read_bytes() == b'B0' and a.read_bytes() == b'A0'
