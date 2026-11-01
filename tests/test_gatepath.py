import os
from savegate.gatepath import gate_path


def test_env_wins():
    assert gate_path('win32', {'SAVEGATE_GATE': 'x'}) == 'x'


def test_native_per_os(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path)); monkeypatch.setenv('USERPROFILE', str(tmp_path))
    h = str(tmp_path)
    assert gate_path('linux', {}) == os.path.join(h, '.config', 'savegate', 'gate.json')
    assert gate_path('win32', {'APPDATA': 'C:/A'}) == os.path.join('C:/A', 'savegate', 'gate.json')
    assert gate_path('darwin', {}) == os.path.join(h, 'Library', 'Application Support', 'savegate', 'gate.json')


def test_legacy_fallback_and_native_preferred(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path)); monkeypatch.setenv('USERPROFILE', str(tmp_path))
    leg = tmp_path / '.config' / 'savegate'; leg.mkdir(parents=True); (leg / 'gate.json').write_text('{}')
    assert gate_path('darwin', {}) == str(leg / 'gate.json')
    nat = tmp_path / 'Library' / 'Application Support' / 'savegate'; nat.mkdir(parents=True); (nat / 'gate.json').write_text('{}')
    assert gate_path('darwin', {}) == str(nat / 'gate.json')
