"""label text types with 'Show Border': the border is the label box grown by the type's Leader/Border Offset, in the type's line style; the opaque
mask stays the box (Revit 2024 PDF, Snowdon Plumbing P105 'NOT FOR CONSTRUCTION' stamp 1706982: border 5.7-6.0 pt outside the white quad, 0.24 pt)."""
import glob, os
import numpy as np
import pytest

PL = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2024/*Plumbing*.rvt")) or [""])[0]


def _parts(monkeypatch, on):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    monkeypatch.setenv("RVT_LABEL_BORDER", "1" if on else "0")
    dec = Decoder(PL); doc = dec.doc()
    ps = [p for p in ViewDrawer(dec, doc).draw(1523229)["prims"] if p.get("elem") == 1706982]
    fr = [p for p in ps if p.get("part") == "frame"][0]; mk = [p for p in ps if p.get("layer") == "mask"][0]
    return np.asarray(fr["pts"][:4], float), np.asarray(mk["loops"][0][:4], float), fr["style"]


@pytest.mark.skipif(not os.path.exists(PL), reason="public sample not present")
def test_stamp_border_offset_and_weight(monkeypatch):
    fr, mk, st = _parts(monkeypatch, True)
    for i in (0, 1):                                                                                         # both side lengths grow by 2 x margin (paper pt)
        grow = (np.linalg.norm(fr[i] - fr[i + 1]) - np.linalg.norm(mk[i] - mk[i + 1])) / 2 * 12 * 72
        assert 5.3 < grow < 6.3
    assert st.get("w", 1) < 0.12                                                                            # pen 1 (0.24 pt), not 0.18 mm
    fr0, mk0, st0 = _parts(monkeypatch, False)
    assert np.allclose(fr0, mk0) and abs(st0["w"] - 0.18) < 1e-9
