"""59: library save_as refuses device/illegal/too-long destination names before writing anything."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.names import check_name
from savegate.errors import SaveError
from savegate.adapters import RawAdapter


@pytest.mark.parametrize('n', ['CON.rvt', 'nul', 'com1.txt.rvt', 'LPT9.dwg', 'a.rvt.', 'a.rvt ', 'a:b.rvt', 'a?.rvt', 'x|y', 'a\x01b'])
def test_windows_names(n):
    with pytest.raises(SaveError): check_name('/d/' + n, platform='win32')


def test_ok_names_and_posix():
    for n in ['conx.rvt', 'a.b.rvt', 'Plan (1).dwg', 'ü.dwg']: check_name('/d/' + n, platform='win32')
    check_name('/d/CON.rvt', platform='linux'); check_name('/d/a:b', platform='linux')
    with pytest.raises(SaveError): check_name('/d/' + 'x' * 221, platform='linux')


def test_save_as_refuses_before_writing(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False)) as d:
        with pytest.raises(SaveError): sg.save_as(d, b'n', str(tmp_path / ('x' * 230)), {'modified': ['file']})
    assert sorted(x for x in os.listdir(tmp_path) if x not in ('j', 'c')) == ['a.bin']


def test_backup_store_is_not_a_destination(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig'); (tmp_path / '.savegate').mkdir()
    with sg.open_doc(str(f), RawAdapter(), sg.Config(require_gate=False)) as d:
        with pytest.raises(SaveError): sg.save_as(d, b'n', str(tmp_path / '.savegate' / 'a.bin.20260101-000000-000-deadbeef'), {'modified': ['file']})
    assert os.listdir(tmp_path / '.savegate') == []
