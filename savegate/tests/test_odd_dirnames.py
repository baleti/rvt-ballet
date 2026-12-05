"""SAVE! in directories named with a trailing space, leading dash, dots, brackets, unicode, or a very long name: saved, no stray files. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

@pytest.mark.parametrize('dn', ['trail ', '-dash', '..dots..', '[br]{ace}', 'zażółć', 'a' * 200, 'sp  ace', '~tilde', '$HOME', '-rf'])
def test_dir(tmp_path, monkeypatch, dn):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    if os.name == 'nt' and (dn != dn.rstrip('. ') or '$' in dn): pytest.skip('Windows strips trailing dots/spaces from folder names')
    d = tmp_path / dn
    try: d.mkdir()
    except OSError: pytest.skip('fs refuses name')
    p = d / 'a.bin'; p.write_bytes(b'orig')
    with sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        sg.save(doc, b'new', {'modified': ['file']})
    assert p.read_bytes() == b'new'
    assert [n for n in os.listdir(d) if n != '.savegate'] == ['a.bin'], os.listdir(d)
    assert sorted(x for x in os.listdir(tmp_path) if x not in ('c', 'j', dn)) == []
