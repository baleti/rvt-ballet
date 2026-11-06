"""external edit with the SAME size and the SAME mtime (restored timestamp) after load must still be refused. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter


def test_same_size_same_mtime(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    p = tmp_path / 'a.bin'; p.write_bytes(b'AAAAAAAA'); st = os.stat(p)
    with sg.open_doc(str(p), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        p.write_bytes(b'BBBBBBBB'); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        with pytest.raises(sg.Conflict):
            sg.save(doc, b'mine', {'modified': ['file']})
    assert p.read_bytes() == b'BBBBBBBB'
    assert [n for n in os.listdir(tmp_path) if n not in ('c', 'j', '.savegate')] == ['a.bin']
