"""interrupt at each SAVE! step on a hard-linked file: the other link keeps the original bytes, this name is old or new. Synthetic."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core, atomic
from savegate.adapters import RawAdapter

STEPS = [(core, '_produce'), (core, 'check_unchanged'), (core, 'make_backup'), (atomic, 'commit_temp'), (core, '_finish_check'), (atomic, 'full_fsync'), (atomic, 'fsync_dir')]


@pytest.mark.parametrize('mod,name', STEPS)
def test_other_link_intact(tmp_path, monkeypatch, mod, name):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    a = tmp_path / 'a.bin'; a.write_bytes(b'orig'); b = tmp_path / 'b.bin'
    try: os.link(a, b)
    except (OSError, NotImplementedError): pytest.skip('no hard links')
    d = sg.open_doc(str(a), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))
    real = getattr(mod, name); n = {'c': 0}
    def boom(*x, **k):
        n['c'] += 1
        if n['c'] == 1 or name == 'check_unchanged' and n['c'] == 2: raise KeyboardInterrupt()
        return real(*x, **k)
    monkeypatch.setattr(mod, name, boom)
    try:
        with pytest.raises((KeyboardInterrupt, sg.SaveError)): sg.save(d, b'new bytes', {'modified': ['file']})
    finally: monkeypatch.undo()
    assert b.read_bytes() == b'orig'
    assert a.read_bytes() in (b'orig', b'new bytes')
    assert not [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp')]
