"""Truncated RVT output: validate must refuse with a clear VerifyFailed message, not a bare AssertionError."""
import os, glob, pytest
from savegate.adapters import RvtAdapter
from savegate.errors import VerifyFailed

def _sample():
    for pat in (os.environ.get('RVT_SAMPLE', ''), os.path.expanduser('~/c1x-work/tail98b/2024_t98b_clean.rvt')):
        if pat and os.path.exists(pat): return open(pat, 'rb').read()
    pytest.skip('no sample .rvt')

def test_half_file_clear_error():
    b = _sample()
    with pytest.raises(VerifyFailed) as ei:
        RvtAdapter().validate(b[:len(b) // 2])
    assert str(ei.value).strip()
