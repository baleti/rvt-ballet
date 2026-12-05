"""gate.json written by Windows Notepad (UTF-8 BOM) or with non-ASCII text is read correctly; garbage still fails closed."""
import os, sys, json, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.core import gate_open


@pytest.mark.parametrize('raw,want', [
    (b'\xef\xbb\xbf{"dwg": {"*": "open"}}', True), (b'{"dwg": {"*": "open"}, "note": "caf\xc3\xa9"}', True),
    (b'\xff\xfe{\x00', False), (b'', False), (b'{"dwg": {"*": "closed"}}', False), (b'\xef\xbb\xbf{"dwg": ', False)])
def test_gate_file(tmp_path, raw, want):
    g = tmp_path / 'g.json'; g.write_bytes(raw)
    assert gate_open('dwg', 'AC1032', sg.Config(gate_file=str(g))) is want
