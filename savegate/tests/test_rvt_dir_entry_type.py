"""c7x-rvtread 2026-11-13: a flipped type byte of the Root Entry (5 -> 0x15) was accepted by the gate but refused by offline Revit 2024 ('docfile has been corrupted'). Autodesk sample, synthetic one-bit flip."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
@pytest.mark.parametrize('entry,bit', [(0, 4), (0, 0), (0, 1), (1, 1), (2, 2), (3, 0)])
def test_dir_type_flip_flagged(entry, bit):
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 48)[0] + 1) * ss; b[base + entry * 128 + 66] ^= 1 << bit
    assert any('directory' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_clean_not_flagged():
    assert not adapters.RvtAdapter().source_damage(open(F, 'rb').read())
