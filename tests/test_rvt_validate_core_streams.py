"""A directory-name flip that hides a core stream must make validate refuse (it only required BasicFileInfo before)."""
import os, re, pytest
from savegate.adapters import RvtAdapter
from savegate.errors import VerifyFailed

def _sample():
    for pat in (os.environ.get('RVT_SAMPLE', ''), os.path.expanduser('~/c1x-work/tail98c/2023_t98c_clean.rvt')):
        if pat and os.path.exists(pat): return open(pat, 'rb').read()
    pytest.skip('no sample .rvt')

@pytest.mark.parametrize('leaf', ['DocumentIncrementTable', 'ContentDocuments', 'History', 'TransmissionData'])
def test_renamed_core_stream_refused(leaf):
    b = _sample(); a = RvtAdapter()
    a.validate(b)                                   # control: the genuine sample passes
    pos = [m.start() for m in re.finditer(re.escape(leaf.encode('utf-16-le')), b) if m.start() % 128 == 0]
    assert pos
    m = bytearray(b); m[pos[0]] ^= 0x20
    with pytest.raises(VerifyFailed) as ei: a.validate(bytes(m))
    assert 'missing' in str(ei.value)

@pytest.mark.parametrize('name', ['Formats/Latest', 'Global/ElemTable', 'Global/History', 'Global/ContentDocuments', 'Contents'])
def test_emptied_core_stream_refused(name, tmp_path):
    import sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
    try: import cfb
    except ImportError: pytest.skip('no write-lab cfb')
    b = _sample(); a = RvtAdapter(); c = cfb.CFB(b); c.streams()[name].data = b''
    p = str(tmp_path / 'e.rvt'); cfb.write(c, p); e = open(p, 'rb').read()
    with pytest.raises(VerifyFailed): a.validate(e)
    assert a.source_damage(e)

@pytest.mark.parametrize('name', ['Formats/Latest', 'Global/ElemTable', 'Global/History', 'Contents', 'TransmissionData', 'BasicFileInfo'])
def test_half_cut_core_stream_refused(name, tmp_path):
    import sys
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
    try: import cfb
    except ImportError: pytest.skip('no write-lab cfb')
    b = _sample(); c = cfb.CFB(b); st = c.streams()[name]; st.data = bytes(st.data)[:len(st.data) // 2]
    p = str(tmp_path / 'h.rvt'); cfb.write(c, p)
    with pytest.raises(VerifyFailed): RvtAdapter().validate(open(p, 'rb').read())
