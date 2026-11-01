"""SAVE! of a file reached through a symlink must update the real file and keep the link (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

pytestmark = pytest.mark.skipif(not hasattr(os, 'symlink'), reason='no symlinks')


def test_symlink_kept_and_target_updated(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    real = tmp_path / 'real'; real.mkdir(); (real / 'a.bin').write_bytes(b'original')
    link_dir = tmp_path / 'links'; link_dir.mkdir()
    link = link_dir / 'a.bin'
    try: os.symlink(real / 'a.bin', link)
    except (OSError, NotImplementedError): pytest.skip('cannot create symlinks')
    with sg.open_doc(str(link), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        sg.save(doc, b'new content', {'modified': ['file']})
    assert os.path.islink(link), 'the symlink was replaced by a regular file'
    assert (real / 'a.bin').read_bytes() == b'new content'
    assert link.read_bytes() == b'new content'
    assert sorted(os.listdir(link_dir)) == ['a.bin'], 'temp/lock files left next to the link'


def test_link_and_real_share_doc_path(tmp_path, monkeypatch):
    """the lock, backup and journal keys come from doc.path: a link and the real name must give the same one"""
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    (tmp_path / 'a.bin').write_bytes(b'x')
    try: os.symlink(tmp_path / 'a.bin', tmp_path / 'l.bin')
    except (OSError, NotImplementedError): pytest.skip('cannot create symlinks')
    c = sg.Config(allow_overwrite=True, require_gate=False)
    d1 = sg.open_doc(str(tmp_path / 'a.bin'), RawAdapter(), c); d2 = sg.open_doc(str(tmp_path / 'l.bin'), RawAdapter(), c)
    assert d1.path == d2.path
