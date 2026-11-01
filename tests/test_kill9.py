"""70: a child process is SIGKILLed at a chosen step of SAVE! (os.kill inside the step, no cleanup code runs): file is exactly old or new bytes, the journal shows an unfinished session, and the NEXT save works and sweeps the orphan temp and lock."""
import os, sys, signal, subprocess, pytest
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(os.name == 'nt', reason='SIGKILL')
CODE = r'''
import sys, os, signal; sys.path.insert(0, %r)
import savegate as sg
from savegate import core, atomic
mod, name = sys.argv[2].split(':'); m = {'core': core, 'atomic': atomic}[mod]; real = getattr(m, name)
def die(*a, **k): os.kill(os.getpid(), signal.SIGKILL)
def wrap(*a, **k):
    r = real(*a, **k); die(); return r
setattr(m, name, die if sys.argv[3] == 'before' else wrap)
from savegate.adapters import RawAdapter
d = sg.open_doc(sys.argv[1], RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False))
sg.save(d, b'new bytes', {'modified': ['file']})
''' % HERE
STEPS = [('core:_produce', 'before'), ('core:_produce', 'after'), ('core:make_backup', 'before'), ('core:make_backup', 'after'), ('atomic:commit_temp', 'before'), ('atomic:commit_temp', 'after'), ('core:_finish_check', 'before')]


@pytest.mark.parametrize('step,when', STEPS)
def test_kill(tmp_path, step, when):
    env = dict(os.environ, SAVEGATE_CACHE=str(tmp_path / 'c'), SAVEGATE_JOURNAL=str(tmp_path / 'j'))
    f = tmp_path / 'a.bin'; f.write_bytes(b'orig')
    rc = subprocess.run([sys.executable, '-c', CODE, str(f), step, when], env=env).returncode
    assert rc == -signal.SIGKILL
    assert f.read_bytes() in (b'orig', b'new bytes')
    sys.path.insert(0, HERE)
    import savegate as sg
    from savegate import journal
    un = journal.unfinished(str(tmp_path / 'j')); assert len(un) == 1 and un[0][1][0]['kind'] == 'open'
    from savegate.adapters import RawAdapter
    cur = f.read_bytes(); os.environ['SAVEGATE_CACHE'] = env['SAVEGATE_CACHE']; os.environ['SAVEGATE_JOURNAL'] = env['SAVEGATE_JOURNAL']
    with sg.open_doc(str(f), RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'second', {'modified': ['file']})
    assert f.read_bytes() == b'second'
    assert [x for x in os.listdir(tmp_path) if x.endswith(('.sgtmp', '.savegate-lock'))] == []
    assert any(open(p, 'rb').read() == cur for _, p, _ in sg.list_backups(str(f)))
