"""SAVE! of a read-only (0444) original: either refuse cleanly with the file untouched, or save atomically keeping mode; never a half-written file (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


def test_readonly_original(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'original'); os.chmod(p, 0o444)
    try:
        with sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
            sg.save(doc, b'new content', {'modified': ['file']})
        ok = True
    except Exception:
        ok = False
    data = p.read_bytes()
    assert data in (b'original', b'new content')
    assert ok == (data == b'new content'), 'reported failure but file changed, or reported success but file unchanged'
    assert (os.stat(p).st_mode & 0o222) == 0, 'read-only bit lost'
    assert sorted(os.listdir(tmp_path)) == ['a.bin', 'c', 'j'] or sorted(x for x in os.listdir(tmp_path) if x not in ('c', 'j')) == ['a.bin'], 'temp files left'
