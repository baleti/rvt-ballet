"""RVT_LEGEND_SAMPLE: an annotation symbol placed in a legend view prints its labels' sample text when the instance has no value
(2022 rst_advanced S-1.0 'Symbol Legend' 159711: view title 159740 prints '1' / 'View Name' / 'View Scale' in Revit's PDF; ours printed nothing)."""
import os
import pytest

RSA = os.path.expanduser('~/rvt-research/corpus/2022/31_rst_advanced_sample_project.rvt')


def _texts(monkeypatch, on):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    monkeypatch.setenv('RVT_LEGEND_SAMPLE', '1' if on else '0')
    dec = Decoder(RSA); doc = dec.doc()
    return {p['text'] for p in ViewDrawer(dec, doc).draw(159711)['prims'] if p.get('t') == 'text' and p.get('elem') == 159740}


@pytest.mark.skipif(not os.path.exists(RSA), reason='public sample not present')
def test_legend_view_title_samples(monkeypatch):
    on = _texts(monkeypatch, True)
    assert {'View Name', 'View Scale'} <= on and any(t.strip() == '1' for t in on), on
    assert not _texts(monkeypatch, False)
