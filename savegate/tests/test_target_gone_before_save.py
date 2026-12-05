"""The original is deleted, truncated to 0 bytes or replaced by a directory between open_doc and save: the save must refuse or recreate safely, never raise an unclassified error or leave temp litter (synthetic)."""
import os, sys, shutil, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


def _open(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'original')
    return p, sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))


@pytest.mark.parametrize('how', ['delete', 'truncate', 'dir'])
def test_target_changed(tmp_path, monkeypatch, how):
    p, doc = _open(tmp_path, monkeypatch)
    if how == 'delete': p.unlink()
    elif how == 'truncate': p.write_bytes(b'')
    else: p.unlink(); p.mkdir()
    try:
        with pytest.raises(sg.Conflict): sg.save(doc, b'new content', {'modified': ['file']})   # external change is a Conflict, never overwritten
    finally: doc.close()
    if how == 'dir': assert p.is_dir()
    elif how == 'truncate': assert p.read_bytes() == b''
    else: assert not p.exists()
    assert [f for f in os.listdir(tmp_path) if f not in ('c', 'j', '.savegate', 'a.bin')] == []
