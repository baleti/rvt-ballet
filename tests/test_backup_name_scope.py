"""66: backups of 'a.rvt' and 'a.rvt.bak' (or 'a.rvt.old') live in one folder store; listing, pruning and RESTORE of one must never see or remove the other's."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import backup as B
from savegate.adapters import RawAdapter


def test_other_document_backups_invisible(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    a = tmp_path / 'a.bin'; b = tmp_path / 'a.bin.old'; a.write_bytes(b'A0'); b.write_bytes(b'B0')
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=2)
    for i in range(1, 5):
        for p, tag in ((b, b'B'), (a, b'A')):
            with sg.open_doc(str(p), RawAdapter(), cfg) as d: sg.save(d, tag + b'%d' % i, {'modified': ['file']})
    la = [open(p, 'rb').read() for _, p, _ in B.list_backups(str(a))]; lb = [open(p, 'rb').read() for _, p, _ in B.list_backups(str(b))]
    assert all(x.startswith(b'A') for x in la), la
    assert all(x.startswith(b'B') for x in lb), lb
    assert len(la) == 2 and len(lb) == 2
    sg.restore(str(a)); assert a.read_bytes().startswith(b'A')
