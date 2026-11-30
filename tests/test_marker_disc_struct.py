"""(c1x-opussheetwords, RVT_MARKER_DISC_STRUCT) a Structural discipline plan lists the elevation markers whose elevation views are Structural:
2022 rst_advanced S-1.0 '01 - Entry Level' (view 119207, discipline 2) prints the South / East / West / 'Elevation 1 - a' markers with '-' labels"""
import os
import pytest

RSA = os.path.expanduser('~/rvt-research/corpus/2022/31_rst_advanced_sample_project.rvt')


def _shown(monkeypatch, flag):
    monkeypatch.setenv('RVT_MARKER_DISC_STRUCT', flag)
    from rvtsheets.decode import Decoder
    from rvtsheets.visibility import Visibility
    dec = Decoder(RSA); vis = Visibility(dec, dec.doc())
    r = vis.elements(119207, explain=True)
    out = r[0] if isinstance(r, tuple) else r
    return {e for e in (2339, 4789, 4801, 128510) if e in out}


@pytest.mark.skipif(not os.path.exists(RSA), reason='public sample not present')
def test_structural_markers_listed(monkeypatch):
    assert _shown(monkeypatch, '1') == {2339, 4789, 4801, 128510}
    assert _shown(monkeypatch, '0') == set()
