"""export-pdf: sheet set resolution keeps the stored order and maps DBDrawing ids to sheets (synthetic stub, no .rvt needed)"""
import pytest
from rvtsheets import exportpdf as X


class F:
    def __init__(s, recs): s.r = recs
    def recs(s, c): return [r for r in s.r if r["class"] == c]
    def rec(s, i): return next((r for r in s.r if r["id"] == i), None)
    def eid(s, v): return int(v)


def mk():
    sets = [{"class": "ViewSheetSet", "id": 1, "fields": {"m_name": "Phase 3", "m_orderedViewSheetList": {"m_dbDrawingIds": [13, 20, 16, 99]}}},
            {"class": "ViewSheetSet", "id": 2, "fields": {"m_name": "Other", "m_orderedViewSheetList": {"m_dbDrawingIds": [10]}}}]
    sh = [{"class": "DBViewDrafting", "id": i, "fields": {"m_dbDrawingId": i + 3}} for i in (10, 13, 17)]
    return F(sets + sh), [{"id": i, "number": n} for i, n in ((10, "A1"), (13, "A2"), (17, "A3"))]


def test_order_and_missing():
    f, summ = mk()
    m = X.set_members(f, "phase 3"); assert m == [13, 20, 16, 99]
    ch, miss = X.sheets_for_drawings(f, summ, m)
    assert [s["number"] for s in ch] == ["A1", "A3", "A2"] and miss == [99]


def test_unknown_set_lists_available():
    f, _ = mk()
    with pytest.raises(KeyError) as e: X.set_members(f, "nope")
    assert "Phase 3" in str(e.value) and "Other" in str(e.value)


def test_safe_name(): assert X.safe_name("A/1 x") == "A_1_x"


def test_2021_layout():
    f = F([{"class": "ViewSheetSet", "id": 1, "fields": {"m_name": "S", "m_sViewSheetIds": [13, 16]}}])
    assert X.set_members(f, "S") == [13, 16]
