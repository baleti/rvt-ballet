"""Datums are not clipped at the viewport: Revit 2022 PDF of rme_basic E101 prints the riser elevations level heads (Level 1 / 94, Level 2 / 3800,
Level 3 / 7300) about 140 mm right of the crop, where our heads already sit (x 543 mm); the old 70 mm datum clip hid them."""
import glob, os, re
import pytest

RME = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2022/*rme_basic*.rvt")) or [""])[0]


@pytest.mark.skipif(not os.path.exists(RME), reason="public sample not present")
def test_e101_level_heads_not_clipped(monkeypatch):
    from rvtsheets.decode import Decoder
    from rvtsheets.compose import sheet_svg
    dec = Decoder(RME); doc = dec.doc()
    s = sheet_svg(dec, 624550, doc, log=lambda *a: None)
    groups = re.findall(r"<g data-view=\"(\d+)\" data-datums=\"1\"([^>]*)>", s)
    assert {g[0] for g in groups} >= {"624641", "624634"} and all("clip-path" not in g[1] for g in groups if "datums3d" not in g[1])      # levels with 2D ends unclipped
    xs = [float(m.group(1)) for m in re.finditer(r"translate\(([-\d.]+) [-\d.]+\)[^>]*><tspan[^>]*>Level 1<", s)]
    assert xs and all(abs(x - 543.1) < 1.0 for x in xs)
    monkeypatch.setenv("RVT_DATUM_NOCLIP", "0")
    s0 = sheet_svg(dec, 624550, doc, log=lambda *a: None)
    assert all("clip-path=\"url(#vpd" in g[1] for g in re.findall(r"<g data-view=\"(\d+)\" data-datums=\"1\"([^>]*)>", s0))


ARCH = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2021/*Arch_Link*.rvt")) or [""])[0]


@pytest.mark.skipif(not os.path.exists(ARCH), reason="public sample not present")
def test_arch_link_3d_extent_levels_clip_near_crop(monkeypatch):
    """Levels on their 3D extents (no per-view 2D ends: Arch Link Roof / Parapet) stay clipped near the crop; levels with 2D ends
    (E101 risers, test above) print outside it."""
    from rvtsheets.decode import Decoder
    from rvtsheets.compose import sheet_svg
    dec = Decoder(ARCH); doc = dec.doc()
    s = sheet_svg(dec, 266837, doc, log=lambda *a: None)
    g3 = re.findall(r"<g data-view=\"(\d+)\" data-datums=\"1\" data-datums3d=\"1\"([^>]*)>", s)
    assert g3 and all("url(#vpd" in a for _, a in g3)
    monkeypatch.setenv("RVT_DATUM_CLIP3D", "0")
    assert "data-datums3d" not in sheet_svg(dec, 266837, doc, log=lambda *a: None)
