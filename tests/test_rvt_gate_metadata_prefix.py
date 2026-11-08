"""KNOWN GAP (c7x-rvtread item 69/70): BasicFileInfo / ProjectInformation are length-prefixed UTF-16 records; the RVT gate does not parse them, so an
SOURCE whose first length prefix is impossible (first record length at BasicFileInfo offset 14 / first prefix byte of ProjectInformation, longer than the stream) is saved with the damage carried over (an output-only flip IS rejected). 3/3 such flips were accepted by SAVE! on the 2024 writer scene.
xfail until the adapter checks prefix <= remaining bytes for these streams."""
import os, sys, pytest
import savegate as sg
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
RTE = WL + '/scenes/classtests/2024_writer_cols2.rte'
pytestmark = pytest.mark.skipif(not os.path.exists(RTE), reason='write-lab scene absent (local only)')

@pytest.mark.parametrize('stream', ['BasicFileInfo', pytest.param('ProjectInformation', marks=pytest.mark.xfail(reason='ProjectInformation layout not yet checked'))])
def test_impossible_length_prefix_is_rejected(tmp_path, stream):
    sys.path.insert(0, WL); import cfb
    from savegate.rvt_elements import elements
    from test_savegate import cfg
    buf0 = open(RTE, 'rb').read()
    c = cfb.CFB(buf0); d = bytearray(c.streams()[stream].data); d[14 if stream == 'BasicFileInfo' else 0] ^= 0xFF; c.streams()[stream].data = bytes(d)
    cfb.write(c, str(tmp_path / 'm.bin')); mod = open(tmp_path / 'm.bin', 'rb').read(); buf = mod; p = tmp_path / 'x.rte'; p.write_bytes(buf)    # the SOURCE itself carries the impossible prefix; output keeps it
    ids = sorted(elements(buf))
    doc = sg.open_doc(str(p), RvtAdapter(elements_fn=elements), cfg())
    with pytest.raises(sg.VerifyFailed): sg.save(doc, mod, {'modified': ['el:%d' % ids[0]]})
