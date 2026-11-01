"""Immutable file (chattr +i / macOS uchg): rename fails with EPERM. Clean error, original intact, no temp left. Simulated EPERM, any OS."""
import os, sys, errno, pytest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import atomic
from savegate.adapters import RawAdapter


def test_eperm_on_replace(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'original')
    def boom(src, dst, *a, **k): raise PermissionError(errno.EPERM, 'Operation not permitted')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        with mock.patch.object(atomic, 'replace_retry', boom), mock.patch('time.sleep', lambda s: None):
            with pytest.raises(Exception) as e:
                sg.save(doc, b'new content', {'modified': ['file']})
    assert not isinstance(e.value, (AttributeError, TypeError, KeyError)), repr(e.value)
    assert f.read_bytes() == b'original'
    assert [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp') or x.startswith('.a.bin')] == []
