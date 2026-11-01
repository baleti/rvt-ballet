"""SAVE AS(overwrite) to another SPELLING of the loaded file (symlink here; case/8.3 on Windows) is a plain SAVE!: gate, lock, conflict check, backup apply, link kept."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.errors import OverwriteDisabled
from savegate.adapters import RawAdapter
pytestmark = pytest.mark.skipif(os.name == 'nt', reason='symlink needs privileges on Windows')


def _doc(tmp_path, mp, **kw):
    mp.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'real.bin'; f.write_bytes(b'orig'); l = tmp_path / 'alias.bin'; l.symlink_to(f)
    return f, l, sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False, **kw))


def test_alias_overwrite_respects_allow_overwrite(tmp_path, monkeypatch):
    f, l, d = _doc(tmp_path, monkeypatch, allow_overwrite=False)
    with d, pytest.raises(OverwriteDisabled): sg.save_as(d, b'new', str(l), {'modified': ['file']}, overwrite=True)
    assert f.read_bytes() == b'orig' and l.is_symlink()


def test_alias_overwrite_keeps_link_and_backs_up(tmp_path, monkeypatch):
    f, l, d = _doc(tmp_path, monkeypatch, allow_overwrite=True)
    with d: r = sg.save_as(d, b'new', str(l), {'modified': ['file']}, overwrite=True)
    assert l.is_symlink() and f.read_bytes() == b'new' and r.backup and open(r.backup, 'rb').read() == b'orig'
