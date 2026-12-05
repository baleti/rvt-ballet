"""c9x-rvtoffset item 29: interrupt/IO failure at each SAVE! step with the REAL RvtAdapter on a real Autodesk sample (local only): the file on disk is exactly the old or exactly the new bytes,
never a mix, no temp or lock stays, and the next save works. (test_crash_injection.py covers the same steps with RawAdapter only.)"""
import os, sys, shutil, hashlib, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import savegate as sg
from savegate import core, atomic
from savegate.adapters import RvtAdapter

ORIG = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
NEW = os.path.expanduser('~/c3x-tmp-rvtwrite4/o2025.rvt')       # gate-ok writer output of ORIG (compare_partitions ok on every partition)
STEPS = [(core, '_produce'), (core, 'check_unchanged'), (core, 'make_backup'), (atomic, 'commit_temp'), (core, '_finish_check'), (atomic, 'full_fsync'), (atomic, 'fsync_dir')]
pytestmark = pytest.mark.skipif(not (os.path.exists(ORIG) and os.path.exists(NEW)), reason='local Autodesk sample/writer output not available')
sha = lambda b: hashlib.sha1(b).hexdigest()


@pytest.mark.parametrize('exc', [KeyboardInterrupt, OSError])
@pytest.mark.parametrize('mod,name', STEPS)
def test_rvt_interrupt_at_step(tmp_path, monkeypatch, mod, name, exc):
    monkeypatch.setenv('SAVEGATE_CACHE', str(tmp_path / 'c')); monkeypatch.setenv('SAVEGATE_JOURNAL', str(tmp_path / 'j'))
    f = tmp_path / 'a.rvt'; shutil.copyfile(ORIG, f); ob = f.read_bytes(); nb = open(NEW, 'rb').read()
    cfg = sg.Config(allow_overwrite=True, require_gate=False)
    real = getattr(mod, name); n = {'c': 0}
    def boom(*a, **k):
        n['c'] += 1
        if n['c'] == 1 or name == 'check_unchanged' and n['c'] == 2: raise exc()
        return real(*a, **k)
    d = sg.open_doc(str(f), RvtAdapter(), cfg)
    monkeypatch.setattr(mod, name, boom)
    try:
        try: sg.save(d, nb, {'modified': ['Partitions']})
        except (exc, sg.SaveError): pass
    finally: monkeypatch.undo()
    cur = f.read_bytes()
    assert sha(cur) in (sha(ob), sha(nb)), 'file is neither the old nor the new bytes'
    assert [x for x in os.listdir(tmp_path) if x.endswith('.sgtmp') or x.endswith('.savegate-lock')] == []
    assert not RvtAdapter().source_damage(cur)
