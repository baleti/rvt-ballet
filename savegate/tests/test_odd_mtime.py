"""files with mtime 0 (1970), far future (year 2200) or a pre-1970 value: SAVE! works, the conflict guard still detects an external edit. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

@pytest.mark.parametrize('mt', [0, 4_102_444_800 * 2, 1, 86400 * 365])
def test_save_and_guard(tmp_path, monkeypatch, mt):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    cfg = sg.Config(allow_overwrite=True, require_gate=False)
    p = tmp_path / 'a.bin'; p.write_bytes(b'orig'); os.utime(p, (mt, mt))
    with sg.open_doc(str(p), RawAdapter(), cfg) as d: sg.save(d, b'new', {'modified': ['file']})
    assert p.read_bytes() == b'new'
    os.utime(p, (mt, mt))
    with sg.open_doc(str(p), RawAdapter(), cfg) as d:
        st = os.stat(p); p.write_bytes(b'xxx'); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        with pytest.raises(sg.Conflict): sg.save(d, b'mine', {'modified': ['file']})
    assert p.read_bytes() == b'xxx'
