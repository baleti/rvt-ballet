"""c6x-opusfams items 118/120: Revit 2024/2025/2026 link unload also stubs the link type's geometry-cache (zone) record (PATTERNS OPUS-FAMS 46). On the Autodesk
HVAC 2024 sample, unloading link type 1525763 leaves no record holding the link extents and a 2-byte stub (80 0e) keyed by the type id, with the
chain value and Adler stamp Revit writes; VM: judge1 of_unloadstub_2024/2025/2026 PASS (2024 output byte-equal to the judged file), fresh-session
bbox null like Revit's own unload). Needs the local sample (skips otherwise)."""
import os, sys, struct, zlib, pytest
SAMPLES = {2024: '~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt', 2025: '~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt', 2026: '~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt'}
STUB = {2024: b'\x80\x0e', 2025: b'\xdd\x0e', 2026: b'\x2c\x0f'}      # Revit's own unload writes these SerializedDummy stubs

def _keyed(buf, eid):
    sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/write-lab', '~/rvt-research')]
    import cfb, rvtw
    out = []
    for n, e in cfb.CFB(buf).streams().items():
        if not n.startswith('Partitions/'): continue
        st = rvtw.Stream(e.data); P = st.payload; b = b''.join(rvtw.read_member(P, pos)[0] for pos, end, _ in rvtw.members(P, P.find(rvtw.GZ)))
        idb = struct.pack('<Q', eid); o = 0
        while True:
            k = b.find(idb, o)
            if k < 0: break
            o = k + 1; i = k - 4; ln = struct.unpack_from('<I', b, k + 12)[0]
            if i >= 0 and 0 < ln < 100000 and i + 24 + ln <= len(b) and struct.unpack_from('<I', b, i + 20 + ln)[0] == ln: out.append(b[i:i + 20 + ln])
    return out

@pytest.mark.parametrize('year', [2024, 2025, 2026])
def test_unload_stubs_extents(monkeypatch, year):
    A = os.path.expanduser(SAMPLES[year])
    if not os.path.exists(A): pytest.skip('needs the local Autodesk sample')
    monkeypatch.setenv('RVTBALLET_ENABLE_LINKLOAD', '1'); monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    from rvtballet import edit
    src = open(A, 'rb').read()
    before = [r for r in _keyed(src, 1525763) if len(r) == 248]
    assert len(before) == 1
    out = edit.apply(src, [{'op': 'set_link_load', 'eid': 1525763, 'value': False}])
    recs = _keyed(out, 1525763)
    assert not [r for r in recs if len(r) == 248], 'extents record still present'
    stub = [r for r in recs if r[20:] == STUB[year]]
    assert len(stub) == 1 and stub[0][12:16] == struct.pack('<I', zlib.adler32(STUB[year])) and stub[0][:4] == before[0][:4]
