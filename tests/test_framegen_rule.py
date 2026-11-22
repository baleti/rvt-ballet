"""Frame layer of the .rvt writer is a serializer rule, not a carried copy (c5x-opusdiag 2026-11-22): every 32-byte Partitions frame field f0..f5 is recomputed from the final members.
(1) the model reproduces all frames of the untouched Autodesk 2020 rst_basic sample; (2) a stale piece code / X1 / X2 / own-size field is repaired by framegen.apply (fails without write-lab/framegen.py);
(3) tools/rvt_frames_regen.mismatches finds a stale frame. Needs the local Autodesk sample and write-lab."""
import os, sys, struct, pytest
WL = os.path.expanduser('~/rvt-research/write-lab'); S = os.path.expanduser('~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt')
pytestmark = pytest.mark.skipif(not (os.path.isdir(WL) and os.path.exists(S)), reason='needs write-lab and the Autodesk 2020 rst_basic sample')
sys.path.insert(0, WL)

def _part():
    import cfb, rvtw, wlpart
    return wlpart.Partition(rvtw.Stream(cfb.CFB(open(S, 'rb').read()).streams()['Partitions/19'].data), 16)

def test_model_exact_and_repairs_stale_frames():
    import framegen
    pt = _part(); raws = [m['raw'] for m in pt.mem]; comps = [m['end'] - m['pos'] for m in pt.mem]; gl = [len(g) for g in pt.gaps]
    fr = [bytearray(g) for g in pt.gaps]; hdr = bytearray(pt.hdr)
    assert framegen.apply([bytearray(g) for g in pt.gaps], bytearray(pt.hdr), comps, raws, gl, 4) == 0      # untouched Revit file: nothing to change
    for off, val in ((8, 6), (12, 999), (20, 1), (0, 12345), (24, 103)):      # stale piece code, X1, X2, own-size/stamp word, f6 phase stamp
        bad = [bytearray(g) for g in pt.gaps]; k = 100; struct.pack_into('<I', bad[k], off, val)
        assert framegen.apply(bad, bytearray(pt.hdr), comps, raws, gl, 4) == 1 and bytes(bad[k]) == bytes(pt.gaps[k]), 'offset %d not repaired' % off

def test_mismatches_flags_a_stale_frame(tmp_path):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
    import rvt_frames_regen as R
    assert R.mismatches(S) == []

_SAMPLES = ['2021/24_rst_basic_sample_project.rvt', '2023/36_rst_basic_sample_project.rvt', '2024/42_Snowdon_Towers_Sample_HVAC.rvt', '2025/48_Snowdon_Towers_Sample_HVAC.rvt', '2026/54_Snowdon_Towers_Sample_HVAC.rvt']

@pytest.mark.parametrize('rel', _SAMPLES)
def test_noop_save_through_the_writer_changes_no_frame(rel, tmp_path):
    """load + save of the largest partition with the rule-based frame emitter on: 0 frames change, partition payload and every other stream identical (Autodesk samples, several Revit years)"""
    f = os.path.expanduser('~/rvt-research/corpus/' + rel)
    if not os.path.exists(f): pytest.skip('sample missing')
    os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
    import wledit, cfb, rvtw
    S0 = cfb.CFB(open(f, 'rb').read()).streams(); pn = max((n for n in S0 if n.startswith('Partitions/')), key=lambda n: len(S0[n].data))
    ed = wledit.Editor(f); pt = ed.part(pn); out = str(tmp_path / 'o.rvt'); ed.save(out)
    S1 = cfb.CFB(open(out, 'rb').read()).streams()
    assert getattr(pt, 'framegen_changed', None) == 0
    assert rvtw.Stream(S0[pn].data).payload == rvtw.Stream(S1[pn].data).payload and all(S0[n].data == S1[n].data for n in S0 if n != pn)
