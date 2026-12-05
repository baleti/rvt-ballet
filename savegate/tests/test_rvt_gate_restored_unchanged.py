"""c1x-opusadds 2026-11-23: a Global/Latest whose stored bytes are re-deflated with IDENTICAL decompressed content (WRITER-GOAL layer 1
proven corruption: Revit 2020 CorruptModel / 2022 ArchiveException 105) is refused by RvtAdapter.extra_checks; the untouched copy is not.
Autodesk template (local corpus). Run: python3 -m pytest tests/test_rvt_gate_restored_unchanged.py"""
import os, sys, glob, struct, zlib, tempfile, pytest
from savegate.adapters import RvtAdapter
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2023/68_Construction-DefaultMetric.rte')))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')


def _restored(b):
    sys.path.insert(0, WL); import cfb, rvtw, olefile
    st = rvtw.Stream(cfb.CFB(b).streams()['Global/Latest'].data); P = bytes(st.payload); i = P.find(rvtw.GZ)
    do = zlib.decompressobj(-15); a = do.decompress(P[i + 10:]); tail = do.unused_data; dl = len(P) - i - 10 - len(tail)
    z = None
    for pick in range(8):      # same content, same deflate length, different deflate bytes
        try: c = rvtw.deflate_to_size(a, dl, pick)
        except (ValueError, TypeError): break
        if c != P[i + 10:i + 10 + dl]: z = c; break
    if z is None: pytest.skip('no different exact-size deflate found')
    new = st.build(P[:i + 10] + z + tail)
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True)
    if len(new) != len(o.openstream('Global/Latest').read()): o.close(); os.unlink(p); pytest.skip('stream length differs')
    o.write_stream('Global/Latest', new); o.close(); r = open(p, 'rb').read(); os.unlink(p); return r


def _bad(b0, b1):
    from savegate.rvt_elements import elements
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b0); ad.snapshot(b1)
    return ad.extra_checks({})


def test_restored_unchanged_latest_refused():
    b = open(fs[0], 'rb').read(); o = _restored(b)
    assert o != b
    bad = _bad(b, o)
    assert any(k == 'restored_unchanged' and 'Global/Latest' in m for k, m in bad), bad


def test_untouched_not_flagged():
    b = open(fs[0], 'rb').read()
    assert not any(k == 'restored_unchanged' for k, _ in _bad(b, b))
