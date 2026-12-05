"""c9x-codexfeed 2026-11-27: damage to the LAST gzip member of a multi-member partition (broken magic or garbled deflate, stream
length kept, page ECC rebuilt) makes the member walker fold that member into the partition tail, so the per-member crc and gap checks
never see it. It must still be refused even when every element is declared modified (worst-case manifest). Two guards hold today (each alone suffices, checked 2026-11-27): the
partition_tail extra check and validate()'s record walk. The untouched rebuild must pass. Autodesk template from the local corpus. Run: python3 -m pytest tests/test_rvt_gate_last_member_damage.py"""
import os, sys, glob, tempfile, pytest
from savegate import core
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/71_*.rte'))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')


def _verify(mode):
    sys.path.insert(0, WL); import cfb, rvtw, wlpart, olefile
    b = open(fs[0], 'rb').read(); S = cfb.CFB(b).streams()
    cand = sorted((len(e.data), n) for n, e in S.items() if n.startswith('Partitions/') and len(wlpart.Partition(rvtw.Stream(e.data)).mem) >= 2)
    n = cand[0][1]; st = rvtw.Stream(S[n].data); m = wlpart.Partition(st).mem[-1]; P = bytearray(st.payload)
    if mode == 'magic': P[m['pos'] + 1] ^= 0x01
    elif mode == 'garbage':
        mid = (m['pos'] + 10 + m['end'] - 8) // 2
        for k in range(mid, min(mid + 24, m['end'] - 9)): P[k] = (P[k] * 7 + 0x5a) & 0xff
    new = st.build(bytes(P))
    p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(b)
    o = olefile.OleFileIO(p, write_mode=True); assert len(new) == len(o.openstream(n).read()); o.write_stream(n, new); o.close()
    out = open(p, 'rb').read(); os.unlink(p)
    assert mode == 'none' or len(wlpart.Partition(rvtw.Stream(cfb.CFB(out).streams()[n].data)).mem) == len(wlpart.Partition(st).mem) - 1
    doc = core.open_doc(fs[0], journal=False)
    return core._verify(doc, out, {'modified': list(doc.adapter.snapshot(b).keys())})


def test_untouched_rebuild_passes(): _verify('none')
@pytest.mark.parametrize('mode', ['magic', 'garbage'])
def test_last_member_damage_refused(mode):
    with pytest.raises(Exception, match='partition_tail|crc|member|ECC'): _verify(mode)
