"""-o pointing at an existing folder / FIFO / symlink to /dev/null named *.rvt, even with --overwrite-output, is refused by check_paths. Fails without the isfile guard (folder and FIFO were passed on to the saver)."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import editcli
with tempfile.TemporaryDirectory() as t:
    src = os.path.join(t, 'i.rvt'); open(src, 'wb').write(b'x')
    d = os.path.join(t, 'd.rvt'); os.mkdir(d); f = os.path.join(t, 'f.rvt'); os.mkfifo(f); n = os.path.join(t, 'n.rvt'); os.symlink('/dev/null', n)
    for o in (d, f, n):
        for ow in (False, True):
            w = editcli.check_paths(src, o, False, ow); assert w and ('not a regular file' in w or 'already exists' in w) and (not ow or 'not a regular file' in w), (o, ow, w)
    g = os.path.join(t, 'g.rvt'); open(g, 'wb').write(b'y')
    assert editcli.check_paths(src, g, False, True) is None and editcli.check_paths(src, g, False, False)
print('ok')
