"""Source deleted / replaced by a directory / dangling link between load and SAVE!: clean refusal, nothing recreated or damaged (synthetic)."""
import os, sys, shutil, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


@pytest.fixture
def doc_in(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'original')
    return f, sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))


def _try(doc):
    with pytest.raises(Exception) as e:
        sg.save(doc, b'new content', {'modified': ['file']})
    assert not isinstance(e.value, (AttributeError, TypeError, KeyError)), repr(e.value)
    return e.value


def test_deleted(tmp_path, doc_in):
    f, doc = doc_in; f.unlink()
    _try(doc)
    assert not f.exists(), 'SAVE! recreated a file the user deleted'


def test_became_directory(tmp_path, doc_in):
    f, doc = doc_in; f.unlink(); f.mkdir(); (f / 'x').write_bytes(b'keep')
    _try(doc)
    assert f.is_dir() and (f / 'x').read_bytes() == b'keep'


def test_replaced_by_other_content(tmp_path, doc_in):
    f, doc = doc_in; f.write_bytes(b'someone else edited')
    _try(doc)
    assert f.read_bytes() == b'someone else edited'
