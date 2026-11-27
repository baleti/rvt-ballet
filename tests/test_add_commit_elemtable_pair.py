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
