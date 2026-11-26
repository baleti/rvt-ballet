"""Scope-box grids in a section run past the box by the annotation offset x scale, as in plans: 2024 Snowdon Plumbing P300
'Sanitary Riser Rear Wall' (1521110, 1:96) grid 1 top end 58.13 ft (Revit 2024 PDF bubble row ~8.3 ft above ours at 50.13)."""
import glob, os
import pytest

F = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2024/*Snowdon*Plumbing*.rvt")) or [""])[0]


def top(monkeypatch, on):
    monkeypatch.setenv("RVT_SCOPEBOX_EXT_SECTION", "1" if on else "0")
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(F); doc = dec.doc()
    d = ViewDrawer(dec, doc).draw(1521110)
    ln = [p for p in d["prims"] if p.get("elem") == 1411074 and p.get("t") == "line" and p.get("part") == "line"]
    assert ln
    return round(max(q[1] for q in ln[0]["pts"]), 1)


@pytest.mark.skipif(not os.path.exists(F), reason="public sample not present")
def test_p300_section_scope_box_grid_extends(monkeypatch):
    assert top(monkeypatch, True) == 58.1
    assert top(monkeypatch, False) == 50.1
