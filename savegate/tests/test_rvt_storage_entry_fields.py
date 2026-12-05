"""c7x-rvtread queue 92: a directory STORAGE entry (type 1) with state bits, start sector or size set was accepted by the gate (2026 Construction template: Formats/Global/Partitions entries, xor 0x10 at state byte 96, start 116, size 120)."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
F = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
@pytest.mark.parametrize('off', [96, 116, 120])
def test_storage_entry_fields_flagged(off):
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 48)[0] + 1) * ss; assert b[base + 128 + 66] == 1   # entry 1 = Formats
    b[base + 128 + off] ^= 0x10
    assert any('directory' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_clean_not_flagged():
    assert not adapters.RvtAdapter().source_damage(open(F, 'rb').read())
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_root_state_flagged():
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 48)[0] + 1) * ss; b[base + 96] ^= 0x10
    assert any('directory' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_partition_name_flagged():
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 48)[0] + 1) * ss
    off = base + 9 * 128; assert bytes(b[off:off + 2]) in (b'6\0', b'7\0', b'5\0', b'4\0', b'1\0', b'2\0', b'3\0', b'8\0', b'9\0')
    b[off] ^= 0x10
    assert any('Partitions member name' in x or 'directory' in x for x in adapters.RvtAdapter().source_damage(bytes(b)))
@pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')
def test_partition_renamed_to_other_number_flagged():
    b = bytearray(open(F, 'rb').read()); ss = 1 << struct.unpack_from('<H', b, 30)[0]
    base = (struct.unpack_from('<I', b, 48)[0] + 1) * ss; off = base + 9 * 128; assert bytes(b[off:off + 4]) == b'6\x001\x00'
    b[off + 2] ^= 1   # '61' -> '60' (a small number, so it occurs in the table by chance)
    assert any('Partitions/60' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
