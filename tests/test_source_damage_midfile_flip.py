"""c1x-rvtlink 2026-11-22: a mid-file bit flip in an untouched partition is carried through edit.apply (set_link_load on the 2026 Snowdon Structural sample
accepts it and writes it into the output), so the in-place save path must refuse such a source first: save.source_damage flags the CRC/ECC failure."""
import os, sys, pytest
A = next((p for p in (os.path.expanduser('~/rvtfix/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt'), '/srv/tank/archives/remote-host-scratch-2026-11-25/c2x-tmp/ip25/2026_55_Snowdon_Towers_Sample_Structural.rvt') if os.path.exists(p)), '')
pytestmark = pytest.mark.skipif(not os.path.exists(A), reason='needs local sample')

def test_midfile_flips_are_flagged():
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import save
    buf = open(A, 'rb').read()
    assert save.source_damage(buf) == []
    for off in (7283145, 21873942, 4892143):
        b = bytearray(buf); b[off] ^= 0x40
        assert save.source_damage(bytes(b)), 'flip at %d not detected' % off
