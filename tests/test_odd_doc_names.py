"""82: documents whose own names look like savegate's temp/lock/backup names, or start with a dot, save and restore without the sweep or prune touching the wrong files."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import atomic
from savegate.adapters import RawAdapter

NAMES = ['.hidden.dwg', '.x.sgtmp', 'a.dwg.savegate-lock', 'a.dwg.lock', 'a.dwg.20260101-000000-000-deadbeef', '.a.dwg.abc123.deadbe.sgtmp']


@pytest.mark.parametrize('n', NAMES)
def test_odd_name(tmp_path, monkeypatch, n):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / n; f.write_bytes(b'orig'); bystander = tmp_path / 'a.dwg'; bystander.write_bytes(b'keep')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        sg.save(d, b'new', {'modified': ['file']})
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d:
        sg.save(d, b'newer', {'modified': ['file']})
    assert f.read_bytes() == b'newer' and bystander.read_bytes() == b'keep'
    sg.restore(str(f)); assert f.read_bytes() == b'new'
    assert [x for x in os.listdir(tmp_path) if x.endswith('.savegate-lock') and x != n] == []
