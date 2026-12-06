"""c4x-rvtgap 2026-12-06: t_flip seed 3 ESCAPE: a 1-byte flip of a FREESECT FAT entry that lies beyond the end of the file was ACCEPTED by the gate. _cfb_tail must flag it."""
import os, struct, pytest
from savegate import adapters
S = os.path.expanduser('~/rvt-research/samples-rfa/racbasicsamplefamily-2026.rfa')

@pytest.mark.skipif(not os.path.exists(S), reason='sample absent')
def test_flipped_free_fat_entry_beyond_file_end_is_flagged():
    b = bytearray(open(S, 'rb').read())
    assert adapters._cfb_tail(bytes(b)) == ''
    ss = 1 << struct.unpack_from('<H', b, 30)[0]; hdr = ss if ss == 4096 else 512
    f0 = struct.unpack_from('<I', b, 76)[0]; nsec = (len(b) - hdr) // ss
    pos = hdr + f0 * ss + 4 * (nsec + 5)            # a FAT entry for a sector that does not exist
    assert b[pos:pos + 4] == b'\xff\xff\xff\xff'
    b[pos] = 0x5c
    assert 'beyond the end' in adapters._cfb_tail(bytes(b))

@pytest.mark.skipif(not os.path.exists(S), reason='sample absent')
def test_nonzero_v4_header_padding_is_flagged():
    b = bytearray(open(S, 'rb').read())
    assert b[26] == 4 and b[30] == 12
    b[2444] = 0xe2
    assert 'header sector' in adapters._cfb_tail(bytes(b))

@pytest.mark.skipif(not os.path.exists(S), reason='sample absent')
def test_nonzero_stream_slack_in_output_refused_and_clean_output_accepted(tmp_path):
    import sys, shutil
    sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
    import wledit, cfb
    from savegate.errors import VerifyFailed
    ed = wledit.Editor(S); ed.set_strings([(7, 'FillPattern.m_name', 'slack test')]); o = str(tmp_path / 'o'); ed.save(o)
    good = open(o, 'rb').read(); ad = adapters.RvtAdapter()
    ad.validate(good)
    c = cfb.CFB(good); e = c.streams()['Global/ElemTable']; hdr = c.ss if c.ss == 4096 else 512
    ch = []; x = e.start
    while x < 0xFFFFFFF0: ch.append(x); x = c.fat[x]
    pos = hdr + ch[-1] * c.ss + (e.size - (len(ch) - 1) * c.ss) + 3
    b = bytearray(good); b[pos] ^= 0x0c
    with pytest.raises(VerifyFailed): ad.validate(bytes(b))
