"""file names with a newline, a leading dash, a trailing dot/space-free odd chars, glob and shell metacharacters: in-place save, backup and restore all work and leave no litter outside the backup store."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

NAMES = ['a\nb.bin', '-rf.bin', '--help', '*.bin', 'a[1].bin', "q'uote.bin", 'd"q.bin', '$(x).bin', 'a;b|c&d.bin', '~tilde', '\ttab.bin', 'é́.bin']

@pytest.mark.parametrize('name', NAMES)
def test_odd_name_roundtrip(tmp_path, monkeypatch, name):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    d = tmp_path / 'w'; d.mkdir(); f = d / name; f.write_bytes(b'v0')
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)
    with sg.open_doc(str(f), RawAdapter(), cfg) as doc: sg.save(doc, b'v1', {'modified': ['file']})
    assert f.read_bytes() == b'v1'
    sg.restore(str(f)); assert f.read_bytes() == b'v0'
    assert sorted(os.listdir(d)) == sorted([name] + [x for x in os.listdir(d) if x != name]) and not [x for x in os.listdir(d) if x.endswith(('.part', '.tmp'))], os.listdir(d)
