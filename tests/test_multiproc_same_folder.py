"""4 processes SAVE! 4 different files (names share prefixes) in ONE folder 12 times each: every file ends with its last bytes, every backup belongs to its own file, no temp/lock left."""
import os, sys, subprocess, pytest
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = r'''
import sys; sys.path.insert(0, %r)
import savegate as sg
from savegate.adapters import RawAdapter
p, tag = sys.argv[1], sys.argv[2].encode()
for i in range(12):
    with sg.open_doc(p, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False, backup_keep=4)) as d:
        sg.save(d, tag + b'-%%d' %% i, {'modified': ['file']})
''' % HERE


def test_four_procs(tmp_path):
    env = dict(os.environ, SAVEGATE_CACHE=str(tmp_path / 'c'), SAVEGATE_JOURNAL=str(tmp_path / 'j'))
    w = tmp_path / 'w'; w.mkdir(); names = ['m.rvt', 'm.rvt.bak', 'm.rvt.old', 'm.rvt.bak.old']
    for n in names: (w / n).write_bytes(b'T' + n.encode() + b'-start')
    ps = [subprocess.Popen([sys.executable, '-c', CODE, str(w / n), 'T' + n], env=env) for n in names]
    assert [p.wait(60) for p in ps] == [0, 0, 0, 0]
    sys.path.insert(0, HERE)
    from savegate import backup as B
    for n in names:
        assert (w / n).read_bytes() == b'T' + n.encode() + b'-11'
        for _, p, _ in B.list_backups(str(w / n)): assert open(p, 'rb').read().startswith(b'T' + n.encode() + b'-'), (n, p)
    assert [x for x in os.listdir(w) if x.endswith(('.sgtmp', '.savegate-lock'))] == []
