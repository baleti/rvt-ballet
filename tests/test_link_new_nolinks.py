"""81: file system without hard links: link_new claims the name with O_EXCL first, never overwrites an existing name, removes only its own placeholder on failure."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import atomic


@pytest.fixture
def nolinks(monkeypatch):
    def nolink(a, b): raise OSError(1, 'Operation not permitted')
    monkeypatch.setattr(os, 'link', nolink)


def test_new_name_published(tmp_path, nolinks):
    t = atomic.write_temp(str(tmp_path / 'n.bin'), b'data'); atomic.link_new(t, str(tmp_path / 'n.bin'))
    assert (tmp_path / 'n.bin').read_bytes() == b'data' and not os.path.exists(t)


def test_existing_name_never_overwritten_even_if_created_late(tmp_path, nolinks, monkeypatch):
    d = tmp_path / 'n.bin'; t = atomic.write_temp(str(d), b'mine')
    real = os.link
    def late(a, b): d.write_bytes(b'THEIRS'); raise OSError(1, 'no links')       # somebody creates it right after our link attempt
    monkeypatch.setattr(os, 'link', late)
    with pytest.raises(FileExistsError): atomic.link_new(t, str(d))
    assert d.read_bytes() == b'THEIRS'


def test_replace_failure_removes_only_placeholder(tmp_path, nolinks, monkeypatch):
    d = tmp_path / 'n.bin'; t = atomic.write_temp(str(d), b'mine')
    def boom(a, b): raise PermissionError(13, 'locked')
    monkeypatch.setattr(atomic, 'replace_retry', boom)
    with pytest.raises(PermissionError): atomic.link_new(t, str(d))
    assert not d.exists()
