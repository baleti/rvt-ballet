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
