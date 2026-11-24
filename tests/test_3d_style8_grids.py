"""display style 8 (realistic with edges) in an orthographic 3D view is drawn shaded like 3-7 (Revit 2022 PDF rst_basic S202 'Structure 3D box Wall')"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import shaded3d


def V(s, kind='3d'): return {'kind': kind, 'display': {'m_model': {'m_surfaces': s}}}


def test_style8_is_shaded(monkeypatch):
    monkeypatch.delenv('RVT_SHADE8_3D', raising=False)
    assert shaded3d.is_shaded(V(8)) and shaded3d.is_shaded(V(4)) and not shaded3d.is_shaded(V(2)) and not shaded3d.is_shaded(V(8, 'plan'))
    monkeypatch.setenv('RVT_SHADE8_3D', '0')
    assert not shaded3d.is_shaded(V(8))


def test_grids_need_levels_in_3d(monkeypatch):
    from rvtsheets.visibility import grid_hidden_3d
    monkeypatch.delenv('RVT_3D_GRIDS_NEED_LEVELS', raising=False)
    assert grid_hidden_3d({-2000240, -2000220 + 1}) and not grid_hidden_3d({-2000011})
    monkeypatch.setenv('RVT_3D_GRIDS_NEED_LEVELS', '0')
    assert not grid_hidden_3d({-2000240})
