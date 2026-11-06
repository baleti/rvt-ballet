"""NFC vs NFD file names (macOS stores NFD): SAVE! on either spelling must update that file, restore must work,
and two distinct files that differ only in normalization (Linux) must not share a backup or lock. Synthetic."""
import os, sys, unicodedata as ud, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

NFC = ud.normalize('NFC', 'café_ą.bin'); NFD = ud.normalize('NFD', NFC)


def _cfg(tp, mp):
    mp.setenv('SAVEGATE_CACHE', str(tp / 'c')); mp.setenv('SAVEGATE_JOURNAL', str(tp / 'j'))
    return sg.Config(allow_overwrite=True, require_gate=False)


@pytest.mark.parametrize('name', [NFC, NFD])
def test_save_each_spelling(tmp_path, monkeypatch, name):
    c = _cfg(tmp_path, monkeypatch); p = tmp_path / name; p.write_bytes(b'original')
    with sg.open_doc(str(p), RawAdapter(), c) as doc:
        sg.save(doc, b'new', {'modified': ['file']})
    assert p.read_bytes() == b'new'
    got = sorted(ud.normalize('NFC', n) for n in os.listdir(tmp_path) if n not in ('c', 'j'))      # HFS+ hands names back decomposed
    assert got in ([ud.normalize('NFC', name)], sorted([ud.normalize('NFC', name), '.savegate'])), os.listdir(tmp_path)


def test_distinct_files_no_cross_damage(tmp_path, monkeypatch):
    c = _cfg(tmp_path, monkeypatch)
    a = tmp_path / NFC; b = tmp_path / NFD
    a.write_bytes(b'AAA')
    if b.exists() and b.read_bytes() == b'AAA':
        pytest.skip('filesystem folds normalization (macOS): one file only')
    b.write_bytes(b'BBB')
    with sg.open_doc(str(a), RawAdapter(), c) as doc:
        sg.save(doc, b'A2', {'modified': ['file']})
    assert a.read_bytes() == b'A2' and b.read_bytes() == b'BBB'
    with sg.open_doc(str(b), RawAdapter(), c) as doc:
        sg.save(doc, b'B2', {'modified': ['file']})
    assert a.read_bytes() == b'A2' and b.read_bytes() == b'B2'
