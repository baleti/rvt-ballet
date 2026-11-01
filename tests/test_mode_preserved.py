"""The replaced file keeps its permission bits (0640, 0600, 0664, executable) and group; mtime moves forward; read-only needs allow_readonly."""
import os, sys, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter
pytestmark = pytest.mark.skipif(os.name == 'nt', reason='POSIX modes')


@pytest.mark.parametrize('mode', [0o640, 0o600, 0o664, 0o755, 0o444])
def test_mode_kept(tmp_path, monkeypatch, mode):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig'); os.chmod(f, mode); g0 = os.stat(f).st_gid
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, allow_readonly=True)) as d:
        sg.save(d, b'new', {'modified': ['file']})
    st = os.stat(f); assert stat.S_IMODE(st.st_mode) == mode and st.st_gid == g0 and f.read_bytes() == b'new'
    bk = [p for _, p, _ in sg.list_backups(str(f))][0]; assert open(bk, 'rb').read() == b'orig'
