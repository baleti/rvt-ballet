"""c5x-opusupgrade 2026-11-30: a changed stream must keep the source's last ECC page size or end on whole pages (_lastpage_resized).
VM-proven escape of the size-only rule: Revit 2025 crashes on Global/DocumentIncrementTable re-stored with last page 1341 (9,65,165) or
1349 (9,65,166), Revit 2026 on 1390 (9,65,171); the shape rule accepts all three. Autodesk Snowdon HVAC 2025 sample; skipped when absent."""
import os, sys, glob, pytest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from savegate import adapters
import cfb, rvtw, ecc, zlib, io
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*HVAC*.rvt')) or [''])[0]
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='no Snowdon HVAC 2025 sample')
GN = 'Global/DocumentIncrementTable'

def _out(tmp_path, N_of):
    src = open(F, 'rb').read(); c = cfb.CFB(src); S = c.streams()
    st = rvtw.Stream(bytes(S[GN].data)); P = bytes(st.payload); i = P.find(rvtw.GZ); raw, end = rvtw.read_member(P, i)
    co = zlib.compressobj(9, zlib.DEFLATED, -15); z = co.compress(raw) + co.flush()
    pay = P[:i] + P[i:i + 10] + z + P[end - 8:end]; r = len(pay) % rvtw.PAGE_PAYLOAD
    N = N_of(st, r)
    S[GN].data = st.build(pay + b'\0' * (ecc.data_capacity(N) - r), N_last=N, keep_spare=False)
    p = str(tmp_path / 'o.rvt'); cfb.write(c, p); return src, open(p, 'rb').read()

def test_resized_flagged(tmp_path):
    src, out = _out(tmp_path, lambda st, r: 1341)
    assert adapters._ecc_last_shape_ok(1341)                     # the size-only rule lets it through
    hits = adapters.RvtAdapter()._lastpage_resized([src, out])
    assert any(GN in m and '1350 -> 1341' in m for _, m in hits), hits

def test_source_size_kept_not_flagged(tmp_path):
    src, out = _out(tmp_path, lambda st, r: st.N_last)
    assert out != src
    assert adapters.RvtAdapter()._lastpage_resized([src, out]) == []

def test_opt_out(tmp_path, monkeypatch):
    src, out = _out(tmp_path, lambda st, r: 1341)
    monkeypatch.setenv('SAVEGATE_RVT_LASTPAGE_KEEP', '0')
    assert adapters.RvtAdapter()._lastpage_resized([src, out]) == []
