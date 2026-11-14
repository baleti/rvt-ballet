"""c5x-fam2020 2026-11-14: RevitPreview4.0 header field-name length prefixes must match the names (one flipped length byte passed every other check). Autodesk-sample family lift, local corpus (skipped when absent)."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/c3x-tmp/f2020/u57/nest2026.rfa')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no family sample')

def _flip(tmp_path, off, val):
    c = cfb.CFB(open(F, 'rb').read()); st = c.streams()['RevitPreview4.0']; x = bytearray(st.data); x[off] = val; st.data = bytes(x)
    p = str(tmp_path / 'x.rfa'); cfb.write(c, p); return open(p, 'rb').read()

def test_clean_not_flagged():
    assert not any('RevitPreview4.0' in e for e in adapters.RvtAdapter().source_damage(open(F, 'rb').read()))

def test_length_prefix_flip_flagged(tmp_path):
    errs = adapters.RvtAdapter().source_damage(_flip(tmp_path, 220, 0x4d))
    assert any('RevitPreview4.0' in e for e in errs), errs
