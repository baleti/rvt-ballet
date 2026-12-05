"""journal/cache directories that cannot be created or written (read-only, a file in the way): the save either completes correctly or refuses with the original untouched; it never writes a half file."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

@pytest.mark.parametrize('mode', ['file_in_way', 'readonly'])
@pytest.mark.parametrize('which', ['SAVEGATE_JOURNAL', 'SAVEGATE_CACHE', 'both'])
def test_unwritable_support_dirs(tmp_path, monkeypatch, mode, which):
    if mode == 'readonly' and os.geteuid() == 0: pytest.skip('root ignores modes')
    for v in ('SAVEGATE_JOURNAL', 'SAVEGATE_CACHE'):
        d = tmp_path / v
        if which in (v, 'both'):
            if mode == 'file_in_way': d.write_bytes(b'x')
            else: d.mkdir(); d.chmod(0o500)
        else: d.mkdir()
        monkeypatch.setenv(v, str(d / 'sub'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'OLD' * 1000)
    cfg = sg.Config(allow_overwrite=True, require_gate=False, backup_keep=20)
    try:
        with sg.open_doc(str(f), RawAdapter(), cfg) as d: sg.save(d, b'NEW' * 1000, {'modified': ['file']})
        ok = True
    except Exception as e:
        ok = False
    data = f.read_bytes()
    assert data in (b'OLD' * 1000, b'NEW' * 1000)
    if ok: assert data == b'NEW' * 1000
    assert not [x for x in os.listdir(tmp_path) if x.endswith(('.part', '.tmp'))]
    for v in ('SAVEGATE_JOURNAL', 'SAVEGATE_CACHE'):
        p = tmp_path / v
        if p.is_dir(): p.chmod(0o700)
    print(mode, which, 'saved' if ok else 'refused')
