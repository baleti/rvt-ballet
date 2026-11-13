"""c7x-rvtread 2026-11-13: mini-FAT entry 100 of the 2026 Autodesk Construction template flipped 101 -> 117 (redirects the last mini-sector of Contents into another stream's chain) was accepted by the gate and refused by offline Revit 2026 (CorruptModelException). Rule: no sector may belong to two stream chains."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_crosslinked_minifat_flagged():
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 60)[0] + 1) * ss; b[base + 400] ^= 0x10
    assert any('cross-linked' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_clean_not_flagged():
    assert not adapters.RvtAdapter().source_damage(open(F, 'rb').read())
