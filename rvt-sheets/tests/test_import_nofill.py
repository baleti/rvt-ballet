"""Imported CAD fills with no fill pattern (id -1 / none) print nothing: 2021 Technical school A2 'Roofing Termination Detail' (228707), DWG import
228746 carries two hatch regions with pattern -1 that we drew as solid black bands (Revit PNG ~8 pct ink there)."""
import glob, os
import pytest

F = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2021/*Technical_school*.rvt")) or [""])[0]


def fills(monkeypatch, on):
    monkeypatch.setenv("RVT_IMPORT_NOFILL", "1" if on else "0")
    monkeypatch.setenv("RVT_CORE_NOCACHE", "1")
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(F); doc = dec.doc()
    d = ViewDrawer(dec, doc).draw(228707)
    return [p for p in d["prims"] if p.get("elem") == 228746 and p.get("t") == "fill" and p.get("color") not in ([255, 255, 255],)]


@pytest.mark.skipif(not os.path.exists(F), reason="public sample not present")
def test_import_fills_without_pattern_not_drawn(monkeypatch):
    assert len(fills(monkeypatch, False)) >= 2
    assert fills(monkeypatch, True) == []
