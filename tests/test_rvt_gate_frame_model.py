"""c9x-codexfeed 2026-11-27: a wrong piece code / X1 / X2 in the frame in front of a RE-WRITTEN member (same raw content, same length, other
deflate bytes, so gap_framing's source comparison does not apply) was accepted by savegate alone, even under an all-modified manifest;
only rvt-ballet's own save._frame_check caught it. Revit rejects wrong piece codes (CArchiveException 105) and stale X1/X2. Now refused
by RvtAdapter._frame_model; the re-deflate-only control passes; SAVEGATE_FRAME_MODEL=0 restores the old (accepting) behaviour, which the
test also asserts so it fails without the check. Autodesk template from the local corpus. Run: python3 -m pytest tests/test_rvt_gate_frame_model.py"""
import os, sys, glob, struct, tempfile, pytest
from savegate import core
WL = os.path.expanduser('~/rvt-research/write-lab')
fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/71_*.rte'))
pytestmark = pytest.mark.skipif(not fs, reason='corpus absent (local only)')
_C = {}


def _base():
    if _C: return _C
    sys.path.insert(0, WL); import cfb, rvtw, wlpart
    b = open(fs[0], 'rb').read(); S = cfb.CFB(b).streams(); best = None
    for n, e in S.items():
        if not n.startswith('Partitions/'): continue
        st = rvtw.Stream(e.data); pt = wlpart.Partition(st); fr = [k for k, g in enumerate(pt.gaps) if len(g) == 32]
        if fr and (best is None or len(fr) > best[0]): best = (len(fr), n, st, pt)
    _, n, st, pt = best; P0 = bytes(st.payload)
    ks = [k for k, g in enumerate(pt.gaps) if len(g) == 32 and struct.unpack_from('<I', bytes(g), 8)[0] == 4]
    for k in ks[len(ks) // 2:]:
        m = pt.mem[k + 1]; zs, ze = m['pos'] + 10, m['end'] - 8
        for pick in range(8):
            try: z = rvtw.deflate_to_size(bytes(m['raw']), ze - zs, pick)
            except Exception: continue
            if len(z) == ze - zs and z != P0[zs:ze]:
                Q = bytearray(P0); Q[zs:ze] = z; _C.update(b=b, n=n, st=st, Q=Q, base=pt.mem[k]['end']); return _C
    pytest.skip('no same-size alternative deflate found')


def _verify(field_off=None, val=None):
    import olefile
    c = _base(); P = bytearray(c['Q'])
    if field_off is not None: struct.pack_into('<I', P, c['base'] + field_off, val(struct.unpack_from('<I', P, c['base'] + field_off)[0]))
    new = c['st'].build(bytes(P)); p = tempfile.mktemp(suffix='.rte'); open(p, 'wb').write(c['b'])
    o = olefile.OleFileIO(p, write_mode=True); assert len(new) == len(o.openstream(c['n']).read()); o.write_stream(c['n'], new); o.close()
    out = open(p, 'rb').read(); os.unlink(p)
    doc = core.open_doc(fs[0], journal=False)
    return core._verify(doc, out, {'modified': list(doc.adapter.snapshot(c['b']).keys())})


MUT = {'code': (8, lambda v: 6), 'x1': (12, lambda v: v + 1), 'x2': (20, lambda v: (v + 4) & 0xffffffff), 'f6': (24, lambda v: v ^ 1)}      # f6 on a code-4 frame: Revit 2024 VM CorruptModelException (c9x f6 batch, 2/2)

def test_redeflate_control_passes(): _verify()
@pytest.mark.parametrize('what', sorted(MUT))
def test_wrong_frame_field_refused(what):
    with pytest.raises(Exception, match='frame_model'): _verify(*MUT[what])
def test_old_behaviour_accepted(monkeypatch):
    monkeypatch.setenv('SAVEGATE_FRAME_MODEL', '0')
    _verify(*MUT['code'])      # proves the test above fails without the new check


def _verify_head(off=None, delta=0):
    """the frame in front of member 0 lives in the partition head (payload bytes 12..44); member 0 re-deflated to the same size"""
    sys.path.insert(0, WL); import cfb, rvtw, wlpart, olefile
    b = open(fs[0], "rb").read(); S = cfb.CFB(b).streams(); best = None
    for n, e in S.items():
        if not n.startswith("Partitions/"): continue
        st = rvtw.Stream(e.data); pt = wlpart.Partition(st)
        if pt.n > 3 and (best is None or pt.n > best[2].n): best = (n, st, pt)
    n, st, pt = best; P0 = bytes(st.payload); m = pt.mem[0]; zs, ze = m["pos"] + 10, m["end"] - 8; Q = None
    for pick in range(8):
        try: z = rvtw.deflate_to_size(bytes(m["raw"]), ze - zs, pick)
        except Exception: continue
        if len(z) == ze - zs and z != P0[zs:ze]: Q = bytearray(P0); Q[zs:ze] = z; break
    if Q is None: pytest.skip("no same-size alternative deflate for member 0")
    if off is not None: struct.pack_into("<I", Q, off, (struct.unpack_from("<I", Q, off)[0] + delta) & 0xffffffff)
    new = st.build(bytes(Q)); p = tempfile.mktemp(suffix=".rte"); open(p, "wb").write(b)
    o = olefile.OleFileIO(p, write_mode=True); o.write_stream(n, new); o.close(); out = open(p, "rb").read(); os.unlink(p)
    doc = core.open_doc(fs[0], journal=False)
    return core._verify(doc, out, {"modified": list(doc.adapter.snapshot(b).keys())})


def test_head_redeflate_control_passes(): _verify_head()
@pytest.mark.parametrize("off,delta", [(24, 1), (24, -1), (32, 4)])      # head-frame X1 (payload +24) and X2 (payload +32)
def test_head_frame_x1_x2_refused(off, delta):
    with pytest.raises(Exception, match="frame_model"): _verify_head(off, delta)
