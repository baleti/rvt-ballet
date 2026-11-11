"""c6x-rvtread 2026-11-11: the RVT source_damage gate must flag single-bit damage in small metadata streams that neither page ECC nor a checksum covers
(whole-stream flip trial with source_damage as judge on the 2024 template: RevitPreview4.0 40/40 flips missed before). Autodesk sample from the local corpus."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no corpus sample')

def _flip(tmp_path, stream, off, bit):
    b = open(F, 'rb').read(); c = cfb.CFB(b); st = c.streams()[stream]; x = bytearray(st.data); x[off] ^= 1 << bit; st.data = bytes(x)
    p = str(tmp_path / 'x.rte'); cfb.write(c, p); return open(p, 'rb').read()

def test_clean_sample_not_flagged():
    assert adapters.RvtAdapter().source_damage(open(F, 'rb').read()) == []

@pytest.mark.parametrize('rel,bit', [(12, 0), (30, 5), (200, 3), ('iend', 1)])
def test_preview_png_flip_detected(tmp_path, rel, bit):
    d = cfb.CFB(open(F, 'rb').read()).streams()['RevitPreview4.0'].data; i = d.find(b'\x89PNG')
    off = d.find(b'IEND') + 5 if rel == 'iend' else i + rel      # a CRC byte of the closing IEND chunk
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 'RevitPreview4.0', off, bit))
    assert any('RevitPreview4.0' in e for e in errs), errs
