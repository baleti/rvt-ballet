"""c7x-rvtread queue 117: Formats/Latest directory size low byte xor 0x10 on a 2022 Autodesk template (size 165042 -> 165026) leaves an incomplete last gzip member; Revit 2022 hangs. The gate must refuse it."""
import os, sys, struct, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2022/63_Precast_Detailing-DefaultMetricCHS.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')

def _entry_off(b, name_idx):
    ss = 1 << struct.unpack_from('<H', b, 30)[0]
    return (struct.unpack_from('<I', b, 48)[0] + 1) * ss + 128 * name_idx

def test_formats_latest_size_flip_flagged():
    b = bytearray(open(F, 'rb').read())
    c = cfb.CFB(bytes(b)); idx = [i for i, e in enumerate(c.entries) if e.name == 'Latest']
    off = _entry_off(b, idx[-1]) + 120      # the Formats/Latest entry is the last 'Latest'
    old = struct.unpack_from('<I', b, off)[0]; b[off] ^= 0x10
    if struct.unpack_from('<I', b, off)[0] > old: pytest.skip('flip grew the size')
    assert any('gzip member' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))

def test_clean_not_flagged():
    assert not adapters.RvtAdapter().source_damage(open(F, 'rb').read())

F24 = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
@pytest.mark.skipif(not os.path.exists(F24), reason='no corpus sample')
def test_formats_latest_size_grown_flagged_by_page_ecc():
    """c7x-rvtread queue 118: 2024 Construction Formats/Latest directory size +16 (173230 -> 173246): the last ECC page no longer verifies; the page check used to skip this stream because it starts with the gzip magic."""
    b = bytearray(open(F24, 'rb').read())
    c = cfb.CFB(bytes(b)); idx = [i for i, e in enumerate(c.entries) if e.name == 'Latest']
    off = _entry_off(b, idx[-1]) + 120; b[off] ^= 0x10
    assert any('ECC' in e for e in adapters.RvtAdapter().source_damage(bytes(b)))
