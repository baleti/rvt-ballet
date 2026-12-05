"""MEP-discipline shaded sections / plans skip architectural / structural surface patterns (viewdraw.mep_no_surfpat, RVT_MEP_NOSURFPAT);
measured on Revit 2023 PDF rme_basic E101 'Power Riser - East' (P .867 -> .911, R .907 -> .901)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import mep_no_surfpat, _MEP_DISC

WALLS, CONDUIT = -2000011, -2008132
DISC = sorted(_MEP_DISC)[0]


def _v(kind='section', surfaces=4, disc=DISC):
    return {'kind': kind, 'discipline': disc, 'display': {'m_model': {'m_surfaces': surfaces}}}


def test_mep_shaded_section_skips_walls(monkeypatch):
    monkeypatch.delenv('RVT_MEP_NOSURFPAT', raising=False); monkeypatch.delenv('RVT_MEP_SHADE_PAPER', raising=False)
    assert mep_no_surfpat(_v(), WALLS, {})
    assert mep_no_surfpat(_v(kind='plan'), WALLS, {})


def test_keeps_mep_categories_and_other_views(monkeypatch):
    monkeypatch.delenv('RVT_MEP_NOSURFPAT', raising=False)
    assert not mep_no_surfpat(_v(), CONDUIT, {})
    assert not mep_no_surfpat(_v(surfaces=2), WALLS, {})          # hidden line: patterns stay
    assert not mep_no_surfpat(_v(disc=1), WALLS, {})               # architectural discipline


def test_subcategory_follows_parent(monkeypatch):
    monkeypatch.delenv('RVT_MEP_NOSURFPAT', raising=False)
    assert mep_no_surfpat(_v(), 123456, {123456: {'parent': WALLS}})


def test_switch(monkeypatch):
    monkeypatch.setenv('RVT_MEP_NOSURFPAT', '0'); assert not mep_no_surfpat(_v(), WALLS, {})
