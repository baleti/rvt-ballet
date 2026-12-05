"""SAVE! of a file whose name is at the length limit (220 bytes, multibyte too): the save succeeds with backup, lock and temp names all valid, or refuses without touching the original (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


@pytest.mark.parametrize('stem', ['a' * 216, 'é' * 108, 'a' * 217, 'é' * 109, 'a' * 200])
def test_boundary_name_inplace(tmp_path, monkeypatch, stem):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / (stem + '.bin')
    try: p.write_bytes(b'original')
    except OSError: pytest.skip('name not creatable here')
    try:
        with sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
            sg.save(doc, b'new content', {'modified': ['file']})
    except sg.SaveError:
        assert p.read_bytes() == b'original'; return      # clean refusal
    assert p.read_bytes() == b'new content'
    assert sorted(f for f in os.listdir(tmp_path) if f not in ('c', 'j', '.savegate')) == [p.name]     # no temp/lock litter next to the file (.savegate is the by-design backup dir)
