"""If the file on disk differs from the verified bytes right after the rename (filesystem fault), SAVE! raises AND puts the backup back (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core
from savegate.adapters import RawAdapter


def test_mismatch_after_rename_restores_previous(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    a = tmp_path / 'a.bin'; a.write_bytes(b'original')
    real = core.atomic.commit_temp
    def corrupting(tmp, dest, **kw):
        real(tmp, dest, **kw); open(dest, 'r+b').write(b'XX')      # fault after the rename
    monkeypatch.setattr(core.atomic, 'commit_temp', corrupting)
    with sg.open_doc(str(a), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        with pytest.raises(sg.errors.DiskError) as e:
            sg.save(doc, b'new content', {'modified': ['file']})
    assert 'restored' in str(e.value)
    assert a.read_bytes() == b'original'
