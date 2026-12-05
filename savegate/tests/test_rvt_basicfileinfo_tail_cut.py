"""c1x-rvtread item 172: a BasicFileInfo with its last bytes cut (directory size intact otherwise) must be flagged by source_damage and refused by validate."""
import os, sys, pytest
SRC = os.path.expanduser('~/c1x-work/ren133/2023_r133_clean.rvt')
WL = os.path.expanduser('~/rvt-research/write-lab')
pytestmark = pytest.mark.skipif(not (os.path.exists(SRC) and os.path.isdir(WL)), reason='no sample / write-lab')

@pytest.mark.parametrize('k', [1, 2, 4, 8, 20])
def test_tail_cut(k):
    sys.path[:0] = [WL]; import cfb
    from savegate.adapters import RvtAdapter
    a = RvtAdapter(); raw = open(SRC, 'rb').read()
    assert a.source_damage(raw) == []
    c = cfb.CFB(raw); e = c.streams()['BasicFileInfo']; e.data = e.data[:-k]
    import tempfile; p = tempfile.mktemp(suffix='.rvt'); cfb.write(c, p)
    try:
        r = a.source_damage(open(p, 'rb').read())
        assert any('BasicFileInfo' in x for x in r), r
        with pytest.raises(Exception): a.validate(open(p, 'rb').read())
    finally: os.unlink(p)
