"""Lab ADD commit (tools/rvt_layout_guard.atomic_commit) must refuse an output whose Global/ElemTable is not the base table plus new rows.
ElemTable-only mutants of the Autodesk rst_basic 2023 sample (one row dropped with the count fixed; next-id counter lowered below existing ids)
pass the output-only product damage gate and the frame check (c2x-opusadds 2026-11-27, ~/c2x-opusadds-work/etmut); the full savegate pair gate
refuses them, but the lab ADD path never ran it, so such a build could reach the Revit VM lanes. Autodesk sample only; skipped when absent."""
import os, struct, sys, tempfile
import pytest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
SRC = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')


def _mutant(mode):
    os.environ['RVT_GEOM'] = '1'
    import rvtgen
    g = rvtgen.Gen(SRC); RW, CTR = g.RW, g.CTR
    def fn(raw):
        raw = bytearray(raw); n = struct.unpack_from('<I', raw, 2)[0]; k = n // 2
        if mode == 'drop': del raw[6 + RW * k:6 + RW * (k + 1)]; struct.pack_into('<I', raw, 2, n - 1)
        else: c = struct.unpack_from('<I', raw, len(raw) - CTR)[0]; struct.pack_into('<I', raw, len(raw) - CTR, c - 5)
        return bytes(raw)
    g.e.global_edit('Global/ElemTable', fn); return g


@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
@pytest.mark.parametrize('mode', ['drop', 'counter'])
def test_lab_add_commit_refuses_elemtable_mutant(monkeypatch, mode):
    monkeypatch.setenv('RVT_CORE_NOCACHE', '1')
    import rvt_layout_guard as LG
    h0 = open(SRC, 'rb').read()
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt')
        with pytest.raises(SystemExit, match='ElemTable is not the base table'):
            LG.atomic_commit(_mutant(mode), out, SRC)
        assert not os.path.exists(out) and not os.path.exists(out + '.part')
        monkeypatch.setenv('RVT_ADD_ETPAIR_GATE', '0')      # documents the gap: every other commit gate accepts this mutant
        LG.atomic_commit(_mutant(mode), out, SRC)
        assert os.path.exists(out)
    assert open(SRC, 'rb').read() == h0


@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
def test_lab_add_commit_refuses_dangling_latest_id(monkeypatch):
    """one member of a Global/Latest id list replaced by an in-gap id that is no element: output-only gate and frame check accept it"""
    monkeypatch.setenv('RVT_CORE_NOCACHE', '1'); os.environ['RVT_GEOM'] = '1'
    import zlib, cfb, rvtw, rvtgen, rvt_layout_guard as LG
    known = set(LG._elemtable(SRC)[0])
    S = cfb.CFB(open(SRC, 'rb').read()).streams(); P = bytes(rvtw.Stream(S['Global/Latest'].data).payload); i = P.find(rvtw.GZ)
    raw = bytearray(zlib.decompressobj(-15).decompress(P[i + 10:])); hit = None
    for k in range(len(raw) - 16):
        c = struct.unpack_from('<I', raw, k)[0]
        if 3 <= c <= 60000 and k + 4 + 4 * c <= len(raw) and struct.unpack_from('<I', raw, k + 4)[0] in known:
            ids = struct.unpack_from('<%dI' % c, raw, k + 4)
            if all(x < y for x, y in zip(ids, ids[1:])):
                for j in range(1, c - 1):
                    v = next((v for v in range(ids[j - 1] + 1, ids[j + 1]) if v not in known and v != ids[j]), None)
                    if v is not None: struct.pack_into('<I', raw, k + 4 + 4 * j, v); hit = v; break
            if hit: break
    assert hit
    def mut():
        g = rvtgen.Gen(SRC); g.e.global_edit('Global/Latest', lambda r: bytes(raw)); return g
    h0 = open(SRC, 'rb').read()
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt')
        with pytest.raises(SystemExit, match='dangling Global/Latest'):
            LG.atomic_commit(mut(), out, SRC)
        assert not os.path.exists(out) and not os.path.exists(out + '.part')
        monkeypatch.setenv('RVT_ADD_LATEST_GATE', '0')
        LG.atomic_commit(mut(), out, SRC)
        assert os.path.exists(out)
    assert open(SRC, 'rb').read() == h0


@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
@pytest.mark.parametrize('stream', ['Global/History', 'Global/DocumentIncrementTable'])
def test_lab_add_commit_refuses_other_stream_change(monkeypatch, stream):
    """a lab ADD may change only ElemTable, Latest and Partitions/* (all VM-passed lab ADDs); a one-byte change in the middle of History / DIT (the damage gate catches a damaged terminator, not this) is refused"""
    monkeypatch.setenv('RVT_CORE_NOCACHE', '1'); os.environ['RVT_GEOM'] = '1'
    import rvtgen, rvt_layout_guard as LG
    def mut():
        g = rvtgen.Gen(SRC); g.e.global_edit(stream, lambda r: bytes(r[:len(r) // 2]) + bytes([r[len(r) // 2] ^ 1]) + bytes(r[len(r) // 2 + 1:])); return g
    h0 = open(SRC, 'rb').read()
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt')
        with pytest.raises(SystemExit, match='stream no verified ADD changes'):
            LG.atomic_commit(mut(), out, SRC)
        assert not os.path.exists(out) and not os.path.exists(out + '.part')
        monkeypatch.setenv('RVT_ADD_FROZEN_GATE', '0')
        LG.atomic_commit(mut(), out, SRC)
        assert os.path.exists(out)
    assert open(SRC, 'rb').read() == h0


@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
@pytest.mark.parametrize('state', ['Enabled', None, 'Central'])
def test_lab_add_commit_refuses_workshared_base(monkeypatch, state):
    """every lab ADD tool commits through atomic_commit; 7 of 11 had no workshared refusal. No Autodesk sample is workshared, so the state is
    injected: anything but 'Not enabled' (incl. unknown/None) must refuse before anything is written"""
    import rvt_layout_guard as LG
    from rvtballet import save as S
    monkeypatch.setattr(S, 'worksharing_state', lambda buf: state)
    class G:
        def commit(self, p): raise AssertionError('commit reached on a workshared base')
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt')
        with pytest.raises(SystemExit, match='workshared model'):
            LG.atomic_commit(G(), out, SRC)
        assert not os.path.exists(out) and not os.path.exists(out + '.part')
