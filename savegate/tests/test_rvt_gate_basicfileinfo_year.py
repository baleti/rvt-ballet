"""c5x-fam2020 2026-11-14: BasicFileInfo 'Format: YYYY' must agree with the leading year string (a changed Format year was accepted before). Autodesk-sample family lift, local corpus (skipped when absent)."""
import os, sys, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb
F = os.path.expanduser('~/c3x-tmp/f2020/u57/a2026.rfa')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no family sample')
il = lambda t: b''.join(bytes([c]) + b'\x00' for c in t.encode())

def _swap(tmp_path, old, new):
    c = cfb.CFB(open(F, 'rb').read()); st = c.streams()['BasicFileInfo']; d = bytes(st.data); assert old in d
    st.data = d.replace(old, new, 1); p = str(tmp_path / 'x.rfa'); cfb.write(c, p); return open(p, 'rb').read()

def test_clean_not_flagged():
    assert not any('BasicFileInfo' in e for e in adapters.RvtAdapter().source_damage(open(F, 'rb').read()))

@pytest.mark.parametrize('yr', ['2025', '2027', '2016'])
def test_format_year_changed_flagged(tmp_path, yr):
    errs = adapters.RvtAdapter().source_damage(_swap(tmp_path, il('ormat: 2026'), il('ormat: ' + yr)))
    assert any('BasicFileInfo' in e and 'year' in e for e in errs), errs
