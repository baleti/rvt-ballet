"""Candidate (item 161/162): RvtAdapter.validate refuses a Contents stream whose footer after the last gzip member was cut below 42 bytes."""
import os, sys, pytest
SRC = os.path.expanduser('~/c1x-work/ren133/2023_r133_clean.rvt')
WL = os.path.expanduser('~/rvt-research/write-lab')
pytestmark = pytest.mark.skipif(not (os.path.exists(SRC) and os.path.isdir(WL)), reason='no sample / write-lab')
@pytest.mark.parametrize('k', [20, 40])
def test_contents_footer_cut(k, tmp_path):
    sys.path[:0] = [WL]; import cfb
    from savegate.adapters import RvtAdapter
    RvtAdapter().validate(open(SRC, 'rb').read())
    c = cfb.CFB(open(SRC, 'rb').read()); e = c.streams()['Contents']; e.data = e.data[:-k]; p = str(tmp_path / 'x.rvt'); cfb.write(c, p)
    with pytest.raises(Exception, match='Contents footer'): RvtAdapter().validate(open(p, 'rb').read())
