import os, time, tempfile
from rvtballet import save

def test_sweep_removes_only_old_own_snap_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    old = tmp_path / 'rvtballet-snap-old'; new = tmp_path / 'rvtballet-snap-new'; other = tmp_path / 'keep-me'
    for d in (old, new, other): d.mkdir(); (d / 'in.rvt').write_bytes(b'x')
    t = time.time() - 7 * 3600; os.utime(old, (t, t)); os.utime(other, (t, t))
    save._sweep_stale_snaps()
    assert not old.exists() and new.exists() and other.exists()


def test_sweep_also_removes_old_rb_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    old = tmp_path / 'rvtballet-rb-old'; new = tmp_path / 'rvtballet-rb-new'
    for d in (old, new): d.mkdir(); (d / 'x.rvt').write_bytes(b'x')
    t = time.time() - 7 * 3600; os.utime(old, (t, t))
    save._sweep_stale_snaps()
    assert not old.exists() and new.exists()


def test_sweep_removes_old_worker_dirs_left_by_a_kill(tmp_path, monkeypatch):
    """c5x-opusyears: SIGKILL during the edit phase of a Revit 2022 SAVE! (tests/test_pre2024_kill_edit_phase.py) left rvtballet-mem-* and rvtballet-hc-*, each a full copy of the model"""
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    t = time.time() - 7 * 3600
    for pfx in ('mem', 'hc', 'hf', 'dc', 'lrb', 'trf', 'gl', 'gd'):
        old = tmp_path / ('rvtballet-%s-old' % pfx); new = tmp_path / ('rvtballet-%s-new' % pfx)
        for d in (old, new): d.mkdir(); (d / 'm.rvt').write_bytes(b'x')
        os.utime(old, (t, t))
    keep = tmp_path / 'rvtballet-cli-old'; keep.mkdir(); os.utime(keep, (t, t))
    save._sweep_stale_snaps()
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == sorted(['rvtballet-cli-old'] + ['rvtballet-%s-new' % p for p in ('mem', 'hc', 'hf', 'dc', 'lrb', 'trf', 'gl', 'gd')]), left
