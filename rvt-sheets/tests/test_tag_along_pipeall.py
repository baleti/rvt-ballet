"""RVT_TAG_ALONG_PIPEALL: pipe tags run along their pipe in every view, RVT_TAG_ALONG_PLANONLY limits only framing tags to plan-like views
(2024 Snowdon Plumbing riser section 1524834 on P300: tag 1697938 on a vertical pipe prints vertical in Revit's PDF; with PLANONLY applied to
pipes P300 words 323 -> 275 / 352, P301 271 -> 238, P303 268 -> 238)."""
import glob, os
import pytest

PL = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Plumbing*.rvt')) or [''])[0]


def _dirs(monkeypatch, on):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    monkeypatch.setenv('RVT_TAG_ALONG_PIPEALL', '1' if on else '0')
    dec = Decoder(PL); doc = dec.doc()
    return [p['x'] for p in ViewDrawer(dec, doc).draw(1524834)['prims'] if p.get('t') == 'text' and p.get('elem') == 1697938]


@pytest.mark.skipif(not os.path.exists(PL), reason='public sample not present')
def test_section_pipe_tag_vertical(monkeypatch):
    on = _dirs(monkeypatch, True)
    assert on and all(abs(x[0]) < 1e-6 and abs(abs(x[1]) - 1) < 1e-6 for x in on), on
    off = _dirs(monkeypatch, False)
    assert off and all(abs(x[1]) < 1e-6 for x in off), off
