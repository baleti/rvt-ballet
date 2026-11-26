"""Section lines in a plan end where the plan's own ExtentElem record puts them (m_croppedHorzExtents along the front cut):
2024 Snowdon Plumbing riser section 1524948 in plan 1363250 (sheet P100) runs 46.0 .. -43.0 ft (Revit 2024 PDF heads there),
the old crop-width extension gave 48.1 .. -35.5 and put every riser head 18 pt off (P100 words 134 -> 156 / 167)."""
import glob, os
import pytest

F = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2024/*Snowdon*Plumbing*.rvt")) or [""])[0]


def ends(monkeypatch, on):
    monkeypatch.setenv("RVT_SECTION_VIEWEXT", "1" if on else "0")
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(F); doc = dec.doc()
    d = ViewDrawer(dec, doc).draw(1363250)
    ln = [p for p in d["prims"] if p.get("elem") == 1524948 and p.get("part") == "line"]
    assert ln
    ys = [q[1] for q in ln[0]["pts"]]
    return round(max(ys), 1), round(min(ys), 1)


@pytest.mark.skipif(not os.path.exists(F), reason="public sample not present")
def test_p100_riser_section_ends_from_view_extents(monkeypatch):
    assert ends(monkeypatch, True) == (46.0, -43.0)
    assert ends(monkeypatch, False) == (48.1, -35.5)
