"""2024 room tags: m_headLocation already is the head; m_tagOffset is not added again (Revit 2024 PDF Snowdon Plumbing P402: room tag 109
Commercial/Retail carries m_tagOffset (0, 5.25 ft) and prints at its head location, like tag 200 whose offset is zero)."""
import glob, os
import pytest

PL = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2024/*Plumbing*.rvt")) or [""])[0]


@pytest.mark.skipif(not os.path.exists(PL), reason="public sample not present")
def test_room_tag_number_at_head_location(monkeypatch):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(PL); doc = dec.doc()

    def y(txt):
        return [p["origin"][1] for p in ViewDrawer(dec, doc).draw(1550912)["prims"] if p.get("t") == "text" and p.get("text") == txt]
    # tag 200 (zero offset): number 1.46 ft below its head location 27.543; tag 109 (head -20.521) must sit the same 1.46 ft below its head
    assert any(abs(v - (27.543 - 1.463)) < 0.05 for v in y("200"))
    assert any(abs(v - (-20.521 - 1.463)) < 0.05 for v in y("109"))
    monkeypatch.setenv("RVT_TAG_HEADLOC_NOOFF", "0")
    assert any(abs(v - (-20.521 - 1.463 + 5.25)) < 0.05 for v in y("109"))
