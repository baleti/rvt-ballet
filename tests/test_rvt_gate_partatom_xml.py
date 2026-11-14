"""c5x-fam2020 2026-11-14: a family whose PartAtom XML no longer parses (one flipped character) must be flagged by source_damage; the clean family must not be.
Autodesk-sample family lift from the local corpus (skipped when absent)."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/c3x-tmp/f2020/u57/a2026.rfa')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no family sample')

def _flip_char(tmp_path, old, new):
    b = open(F, 'rb').read(); c = cfb.CFB(b); st = c.streams()['PartAtom']; d = bytes(st.data); assert old in d
    st.data = d.replace(old, new, 1); p = str(tmp_path / 'x.rfa'); cfb.write(c, p); return open(p, 'rb').read()

def test_clean_not_flagged():
    assert not any('PartAtom' in e for e in adapters.RvtAdapter().source_damage(open(F, 'rb').read()))

def test_broken_closing_tag_flagged(tmp_path):
    errs = adapters.RvtAdapter().source_damage(_flip_char(tmp_path, b'</A:variationCount>', b'</A:variationCoun/>'))
    assert any('PartAtom' in e for e in errs), errs
