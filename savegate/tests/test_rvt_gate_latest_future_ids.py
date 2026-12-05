"""c6x-opusfams 2026-11-25 (OPUS-FAMS 16): Global/Latest may not gain a reference to an id above the output's own ElemTable id
counter (no such element can exist). Research transplants left witness ids un-remapped inside Latest records that the count-prefixed
list scan (latest_ids) does not parse; Revit opened them and silently dropped elements. Untouched passes.
Local only (Autodesk Revit 2025 Construction template from the corpus). Run: python3 -m pytest tests/test_rvt_gate_latest_future_ids.py"""
import os, sys, glob, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
RTE = (sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Construction-DefaultMetric.rte'))) or [''])[0]
pytestmark = pytest.mark.skipif(not os.path.exists(RTE), reason='Autodesk 2025 template absent (local only)')


def _gz(S, n):
    import rvtw
    P = bytes(rvtw.Stream(S[n].data).payload); i = P.find(rvtw.GZ); d = zlib.decompressobj(-15); raw = d.decompress(P[i + 10:])
    return P, i, raw, d.unused_data


def _mutated(b):
    """replace ONE 8-byte occurrence of an existing element id in Global/Latest by counter + 5, re-deflate, rewrite the stream"""
    sys.path.insert(0, WL); import cfb, rvtw
    C = cfb.CFB(b); S = C.streams()
    _, _, et, _ = _gz(S, 'Global/ElemTable'); n = struct.unpack_from('<I', et, 2)[0]
    assert len(et) - 6 - 40 * n == 24, 'expected the 2024+ 40-byte row layout'
    ctr = int.from_bytes(et[len(et) - 12:len(et) - 4], 'little')
    ids = [int.from_bytes(et[6 + 40 * k:6 + 40 * k + 8], 'little') for k in range(n)]
    P, i, raw, un = _gz(S, 'Global/Latest')
    for v in sorted(ids, reverse=True):
        k = raw.find(struct.pack('<Q', v))
        if k >= 0: break
    else: pytest.skip('no element id found in Global/Latest')
    raw = raw[:k] + struct.pack('<Q', ctr + 5) + raw[k + 8:]
    co = zlib.compressobj(9, zlib.DEFLATED, -15); z = co.compress(raw) + co.flush()
    gz = P[:i + 10] + z + struct.pack('<II', zlib.crc32(raw) & 0xffffffff, len(raw)) + un[8:]
    S['Global/Latest'].data = rvtw.Stream(S['Global/Latest'].data).build(gz)
    p = tempfile.mktemp(suffix='.rte'); cfb.write(C, p); r = open(p, 'rb').read(); os.unlink(p); return r, ctr + 5


def _checks(b, out):
    from savegate.rvt_elements import elements
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b); ad.snapshot(out); return ad.extra_checks({})


def test_future_id_in_latest_refused():
    b = open(RTE, 'rb').read(); out, fid = _mutated(b)
    bad = _checks(b, out)
    hit = [m for k, m in bad if k == 'latest_future_ids']
    assert hit and str(fid) in hit[0], bad


def test_untouched_passes():
    b = open(RTE, 'rb').read()
    assert not [k for k, _ in _checks(b, b) if k == 'latest_future_ids']
