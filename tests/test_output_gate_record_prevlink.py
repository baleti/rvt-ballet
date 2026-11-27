"""The save's output gate must refuse a partition where ONE record's predecessor-length link (bytes 0..4 of the record = previous record's L)
is wrong while every other byte (Adler, L, gzip CRC, frames) is consistent. Revit opens such a file without a dialog but SILENTLY DROPS the
predecessor element (VM ar23x, 2026-11-27: a record carried from a Revit witness kept the witness file's link; 2 rooms + 2 tags lost).
The frame check alone accepts it (frames are derived from L), so the savegate damage rule is the only guard: pin it.
Autodesk sample only; skipped when absent."""
import os, struct, sys, tempfile
import pytest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
SRC = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')

@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
def test_wrong_record_prevlink_is_refused(monkeypatch):
    monkeypatch.setenv('RVT_CORE_NOCACHE', '1')
    import rvtgen
    from rvtballet import save as S
    tr, wh = rvtgen.row_partitions(SRC); eid = 1474381
    g = rvtgen.Gen(SRC, part=wh[eid]); i, ln = g.locate(eid)['rec']; A = struct.unpack_from('<I', bytes(g.bj[i:i + 4]))[0]
    pt = g.pt; g.edits = [(i + 0.5, lambda: pt.replace(i, 4, struct.pack('<I', A + 8)))]
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt'); g.commit(out); nb = open(out, 'rb').read()
    src = open(SRC, 'rb').read()
    S._frame_check(src, nb)      # documents the gap: the frame layer does not see it
    monkeypatch.setenv('RVTBALLET_OUTPUT_GATE', '0')
    S._refuse_bad_output(nb)     # container-only check: accepted (this is what the damage rule adds)
    monkeypatch.setenv('RVTBALLET_OUTPUT_GATE', '1')
    with pytest.raises(Exception, match='preceded by a length'):
        S._refuse_bad_output(nb)


@pytest.mark.skipif(not os.path.exists(SRC), reason='Autodesk rst_basic 2023 sample not present')
def test_lab_add_commit_refuses_wrong_prevlink(monkeypatch):
    """tools/rvt_layout_guard.atomic_commit (every lab ADD tool's writer) runs the same damage gate: nothing is written (no OUT, no .part).
    Before 2026-11-27 it wrote the file and it went to the Revit VM (ar23x: 4 elements dropped; xvport 2023: no Revit result)."""
    monkeypatch.setenv('RVT_CORE_NOCACHE', '1')
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import rvtgen, rvt_layout_guard as LG
    tr, wh = rvtgen.row_partitions(SRC); eid = 1474381
    g = rvtgen.Gen(SRC, part=wh[eid]); i, ln = g.locate(eid)['rec']; A = struct.unpack_from('<I', bytes(g.bj[i:i + 4]))[0]
    pt = g.pt; g.edits = [(i + 0.5, lambda: pt.replace(i, 4, struct.pack('<I', A + 8)))]
    h0 = open(SRC, 'rb').read()
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'm.rvt')
        with pytest.raises(SystemExit, match='product damage gate'):
            LG.atomic_commit(g, out)
        assert not os.path.exists(out) and not os.path.exists(out + '.part')
    assert open(SRC, 'rb').read() == h0
