"""3D views: a rebar set is hidden by its concrete unless one of its cells lists the view in m_detailViewIds ('View unobscured').
2022 rst_basic S001 'Structure (Complete)': none of the 346 sets lists the view; Revit's PDF shows no bars, ours drew them all (P .811 -> .907)."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import ViewDrawer


def _vd(cells):
    vd = ViewDrawer.__new__(ViewDrawer)
    vd.f = types.SimpleNamespace(rec=lambda eid: {'fields': {'m_cellList': {'obj': {'m_cells': [{'obj': c} for c in cells]}}}})
    return vd


def test_listed_view_is_unobscured():
    vd = _vd([{'m_detailViewIds': '[EID(1250103), EID(515290)]', 'm_showSolidViewIds': '[]'}])
    assert vd._rebar_unobscured(7, {'id': 1250103})
    assert not vd._rebar_unobscured(7, {'id': 1141621})


def test_solid_list_alone_is_not_unobscured():
    vd = _vd([{'m_detailViewIds': '[]', 'm_showSolidViewIds': '[EID(1141621)]'}])
    assert not vd._rebar_unobscured(7, {'id': 1141621})


def test_no_cells_is_obscured():
    vd = _vd([])
    assert not vd._rebar_unobscured(7, {'id': 1141621})


def test_occlusion_only_from_revit_2021():
    vd = _vd([])
    vd._file_year_ = 2020; assert not vd._rebar3d_occ_year()      # Revit 2020 PNG export prints the bars (rst_basic S001)
    vd._file_year_ = 2022; assert vd._rebar3d_occ_year()
    vd._file_year_ = None; assert vd._rebar3d_occ_year()
