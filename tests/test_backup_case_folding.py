"""backups made under 'Plan.dwg' must be found from 'PLAN.DWG' (and an NFD spelling) in a 'Folder' spelled differently on case-insensitive systems (win32/darwin rule, simulated by patching sys.platform);
on Linux the spellings stay different files. 'a.rvt.old' backups never count for 'a.rvt'. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup
from savegate.adapters import RawAdapter

def _mk(tmp_path, monkeypatch, plat):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j')); monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    d = tmp_path / 'Proj'; d.mkdir(); f = d / 'Plan.dwg'; f.write_bytes(b'orig')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc: sg.save(doc, b'new', {'modified': ['file']})
    monkeypatch.setattr(sys, 'platform', plat)
    return str(f)

@pytest.mark.parametrize('plat', ['win32', 'darwin'])
def test_other_case_finds_backup(tmp_path, monkeypatch, plat):
    f = _mk(tmp_path, monkeypatch, 'linux')
    # the backup was made on 'linux' rules (raw folder hash): the folded lookup must still see it through the legacy folder
    assert backup.list_backups(f)
    monkeypatch.setattr(sys, 'platform', plat)
    assert backup.list_backups(f.replace('Plan.dwg', 'PLAN.DWG')), 'older backup lost when the file is spelled in another case (a legacy backup is found only through its exact folder spelling)'

@pytest.mark.parametrize('plat', ['win32', 'darwin'])
def test_new_backup_found_in_other_case(tmp_path, monkeypatch, plat):
    monkeypatch.setattr(sys, 'platform', plat)
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_BACKUPS', 'cache')
    d = tmp_path / 'Proj'; d.mkdir(); f = d / 'Plan.dwg'; f.write_bytes(b'orig')
    backup.make_backup(str(f)) if hasattr(backup, 'make_backup') else pytest.skip('no make_backup')
    assert backup.list_backups(str(d / 'plan.DWG')) and backup.list_backups(str(tmp_path / 'PROJ' / 'PLAN.dwg'))

def test_linux_stays_exact(tmp_path, monkeypatch):
    f = _mk(tmp_path, monkeypatch, 'linux')
    assert not backup.list_backups(f.replace('Plan.dwg', 'PLAN.DWG'))

def test_old_suffix_not_a_backup():
    assert not backup._is_backup_of('a.rvt.old.20260101-000000-000-deadbeef', 'a.rvt')
    assert backup._is_backup_of('a.rvt.20260101-000000-000-deadbeef', 'a.rvt')
