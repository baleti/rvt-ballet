"""The RVT adapter imports cfb from the write-lab library; fail loudly if that copy lacks the chain-length guard
(a one-bit FAT flip once made it allocate 12 GB). Skipped when the lib is absent."""
import os, sys, struct, pytest
LIB = os.environ.get('SAVEGATE_RVT_LIB') or os.path.expanduser('~/rvt-research/write-lab')
pytestmark = pytest.mark.skipif(not os.path.isfile(os.path.join(LIB, 'cfb.py')), reason='write-lab absent')

def test_chain_loop_fails_fast():
    sys.path.insert(0, LIB); import cfb
    c = cfb.CFB.__new__(cfb.CFB); c.ss = 512; c.buf = bytes(512 * 8); c.fat = [1, 0, 0, 0, 0, 0, 0, 0]   # sector 0 -> 1 -> 0 loop
    with pytest.raises(AssertionError): c._chain(0)
