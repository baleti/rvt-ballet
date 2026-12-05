"""durability order of an overwrite (power-loss safety, checked by call order since SIGKILL cannot lose the page cache): temp data fsynced BEFORE the rename over the target, directory fsynced AFTER it."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import atomic
from savegate.adapters import RawAdapter


def test_fsync_order(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig'); ev = []
    real_ff, real_rr, real_fd = atomic.full_fsync, atomic.replace_retry, atomic.fsync_dir
    def ff(fd): ev.append('fsync_file'); return real_ff(fd)
    def rr(a, b, *k, **kw): ev.append('rename:' + os.path.basename(b)); return real_rr(a, b, *k, **kw)
    def fd_(p): ev.append('fsync_dir'); return real_fd(p)
    real_wt = atomic.write_temp
    def wt(dest, data):
        ev.append('wt_start:' + os.path.basename(dest)); r = real_wt(dest, data); ev.append('wt_end:' + os.path.basename(dest)); return r
    monkeypatch.setattr(atomic, 'write_temp', wt)
    monkeypatch.setattr(atomic, 'full_fsync', ff); monkeypatch.setattr(atomic, 'replace_retry', rr); monkeypatch.setattr(atomic, 'fsync_dir', fd_)
    d = sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))
    sg.save(d, b'new bytes', {'modified': ['file']})
    assert f.read_bytes() == b'new bytes'
    i = max(k for k, e in enumerate(ev) if e == 'rename:a.bin')                 # the rename over the target (backups use other names)
    a, b = ev.index('wt_start:a.bin'), ev.index('wt_end:a.bin')
    assert 'fsync_file' in ev[a:b] and b < i, ev                                # the target's temp data was synced inside write_temp, before the rename
    assert 'fsync_dir' in ev[i + 1:], ev                                        # directory entry synced after it
