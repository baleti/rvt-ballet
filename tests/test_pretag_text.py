"""Plain texts of a model family's pretagging annotation print: 2022 rme_basic E201 lighting plan (view 434394) has 21 'OS' texts beside the
wall-hosted occupancy sensors in the Revit 2022 PDF; they live in FamilySymbol.m_pretaggingGNodes as GRichText."""
import glob, os
import pytest

RME = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2022/*rme_basic*.rvt")) or [""])[0]


def count_os(monkeypatch, on):
    monkeypatch.setenv("RVT_PRETAG_TEXT", "1" if on else "0")
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(RME); doc = dec.doc()
    d = ViewDrawer(dec, doc).draw(434394)
    return sum(1 for p in d["prims"] if p.get("t") == "text" and str(p.get("text")).strip() == "OS")


@pytest.mark.skipif(not os.path.exists(RME), reason="public sample not present")
def test_e201_occupancy_sensor_texts(monkeypatch):
    assert count_os(monkeypatch, True) == 21
    assert count_os(monkeypatch, False) == 0
