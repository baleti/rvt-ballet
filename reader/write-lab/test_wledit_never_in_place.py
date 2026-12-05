"""wledit.Editor.save refuses to write over its own input (same path or a hard link) and leaves it byte-identical; a
different target still saves (c3x-opusjudge 2026-11-23: 39 lab writers committed with no in-place guard). Local Autodesk
template; skip when absent."""
import os, sys, shutil, hashlib, tempfile
import pytest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk template not present')


def test_save_never_in_place():
    import wledit
    d = tempfile.mkdtemp(); f = os.path.join(d, 'm.rte'); shutil.copy(SRC, f); os.link(f, os.path.join(d, 'l.rte'))
    h = hashlib.sha256(open(f, 'rb').read()).hexdigest(); e = wledit.Editor(f)
    os.environ.pop('WLEDIT_INPLACE', None)
    for t in (f, os.path.join(d, 'l.rte')):
        with pytest.raises(RuntimeError): e.save(t)
    assert hashlib.sha256(open(f, 'rb').read()).hexdigest() == h
    e.save(os.path.join(d, 'o.rte')); assert os.path.getsize(os.path.join(d, 'o.rte')) > 0
    shutil.rmtree(d)
