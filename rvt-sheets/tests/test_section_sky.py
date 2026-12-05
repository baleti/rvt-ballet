"""shaded sections / elevations with a gradient background (m_type 257): sky colour at the top fading linearly to the background colour
(Commercial 2020 'East': sky 171,207,226 -> 242; Revit PNG rows 2 / 30 / 50 pct: 172,208,226 / 194,218,231 / 209,226,235)"""
import io
import numpy as np
from PIL import Image
from rvtsheets import shaded3d


def test_gradient_background(monkeypatch):
    monkeypatch.delenv('RVT_SECTION_SKY', raising=False)
    monkeypatch.setattr(shaded3d, 'view_background', lambda d, vid: {'m_type': 257, 'm_skyColor': 14864299, 'm_backgroundColor': 15921906})
    sky, lin = shaded3d.section_sky(None, 1)
    assert sky == ((171, 207, 226), (242, 242, 242)) and lin
    png, w, h = shaded3d.render(np.zeros((0, 3, 3)), np.zeros((0, 3)), np.ones(0), np.array([0, 0, 10.0]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
                                np.array([0, 0, -1.0]), None, None, 50, False, ortho_half=(1, 1), sky=sky, horizon=lin)
    a = np.asarray(Image.open(io.BytesIO(png)).convert('RGB')).astype(int)
    assert abs(a[1, 0, 0] - 172) <= 2 and abs(a[15, 0, 0] - 192) <= 3 and abs(a[25, 0, 0] - 207) <= 3


def test_other_backgrounds_white(monkeypatch):
    monkeypatch.setattr(shaded3d, 'view_background', lambda d, vid: {'m_type': 0})
    assert shaded3d.section_sky(None, 1) == (((255, 255, 255), (255, 255, 255)), False)
    monkeypatch.setattr(shaded3d, 'view_background', lambda d, vid: {'m_type': 257, 'm_skyColor': 1, 'm_backgroundColor': 2})
    monkeypatch.setenv('RVT_SECTION_SKY', '0')
    assert shaded3d.section_sky(None, 1)[1] is False
