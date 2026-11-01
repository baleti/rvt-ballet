"""Target file writable but its folder is not: a clean refusal, original byte-identical, nothing left behind (synthetic, POSIX)."""
import os, sys, stat, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

pytestmark = pytest.mark.skipif(os.name == 'nt' or (hasattr(os, 'geteuid') and os.geteuid() == 0), reason='needs POSIX non-root')


def test_readonly_folder(tmp_path, monkeypatch):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    d = tmp_path / 'ro'; d.mkdir(); f = d / 'a.bin'; f.write_bytes(b'original')
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as doc:
        os.chmod(d, stat.S_IRUSR | stat.S_IXUSR)
        try:
            with pytest.raises(Exception) as e:
                sg.save(doc, b'new content', {'modified': ['file']})
        finally: os.chmod(d, 0o700)
    assert f.read_bytes() == b'original', 'original damaged'
    assert sorted(os.listdir(d)) == ['a.bin'], os.listdir(d)
    assert not isinstance(e.value, (AttributeError, TypeError, KeyError)), repr(e.value)
    print(type(e.value).__name__, e.value)
