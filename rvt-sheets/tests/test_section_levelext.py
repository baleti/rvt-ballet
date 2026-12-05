"""plan section lines: a plan without its own extent record for a section takes the record of another plan of the same level, uncropped
(Revit 2024 PDFs, Snowdon Plumbing 'Working EW' 1537815: P103 (L3 sanitary plan 1363210, no record) prints the L3 water plan's 39.8 .. 62.6 ft)."""
import glob, os, types
import pytest

PL = (glob.glob(os.path.expanduser("~/rvt-research/corpus/2024/*Plumbing*.rvt")) or [""])[0]


@pytest.mark.skipif(not os.path.exists(PL), reason="public sample not present")
def test_same_level_extent_record(monkeypatch):
    from rvtsheets.decode import Decoder
    from rvtsheets.annot import section_extent_record
    dec = Decoder(PL)
    dr = types.SimpleNamespace(f=dec.f, doc=dec.doc())
    own = section_extent_record(dr, 1550922, 1537815)                       # PLAN L3 Water: its own record
    assert abs(own['m_croppedHorzExtents'][0] - 39.79) < 0.01
    got = section_extent_record(dr, 1363210, 1537815)                        # L3 sanitary plan: borrowed, uncropped only
    assert list(got) == ['m_horzExtents'] and abs(got['m_horzExtents'][0] - 39.79) < 0.01 and abs(got['m_horzExtents'][1] - 62.60) < 0.01
    dr2 = types.SimpleNamespace(f=dec.f, doc=dr.doc)
    monkeypatch.setenv("RVT_SECTION_LEVELEXT", "0")
    assert section_extent_record(dr2, 1363210, 1537815) == {}
