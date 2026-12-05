"""SAVE! of a hard-linked file: no torn data anywhere, the other link keeps the old bytes intact, and the user is told (synthetic)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


def test_hardlink_other_name_intact_and_warned(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    a = tmp_path / 'a.bin'; a.write_bytes(b'original'); b = tmp_path / 'b.bin'
    try: os.link(a, b)
    except (OSError, NotImplementedError): pytest.skip('no hard links')
    with sg.open_doc(str(a), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        r = sg.save(doc, b'new content', {'modified': ['file']})
    assert a.read_bytes() == b'new content' and b.read_bytes() == b'original'
    assert any('hard link' in w for w in r.report.get('warnings', []))
