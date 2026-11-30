"""(c1x-opussheetwords, RVT_LEVEL_KEEP2D) a level whose stored ends both lie outside the crop is drawn across the annotation crop region, but an
end stored as the view's own 2D end stays put (2022 rst_basic S206 West elevation 8237: 'Top of Parapet' 196629 bubble end 2D at u 84.19, free
end from 3D: Revit's PDF line ends at 84.19 like the levels drawn with leaders, head level with theirs; was clipped to 82.31)"""
import os
import pytest

RST = os.path.expanduser('~/rvt-research/corpus/2022/30_rst_basic_sample_project.rvt')


def _end(monkeypatch, flag):
    monkeypatch.setenv('RVT_LEVEL_KEEP2D', flag)
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(RST); vd = ViewDrawer(dec, dec.doc()); d = vd.draw(8237)
    prims = d['prims'] if isinstance(d, dict) and 'prims' in d else d
    xs = [q[0] for p in prims if p.get('elem') == 196629 and p.get('t') == 'line' and all(abs(q[1] - 15.75) < 0.05 for q in p['pts']) for q in p['pts']]
    return max(xs)


@pytest.mark.skipif(not os.path.exists(RST), reason='public sample not present')
def test_bubble_end_2d_kept(monkeypatch):
    assert abs(_end(monkeypatch, '1') - 84.19) < 0.05
    assert abs(_end(monkeypatch, '0') - 82.31) < 0.05
