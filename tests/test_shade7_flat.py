"""display style m_surfaces 7 (Consistent Colors, m_lighting 0): faces print in their flat material colour, independent of the light (Revit 2024 PDF, Snowdon Site G100)"""
import io
import numpy as np
from PIL import Image
from rvtsheets.shaded3d import render


def _px(flat):
    # one big triangle tilted away from the light, seen from +z
    tris = np.array([[[-10, -10, 0], [10, -10, 5], [0, 10, 0]]], float)
    col = np.array([[105, 187, 199]], float)
    png, w, h = render(tris, col, np.ones(1), np.array([0, 0, 50.0]), np.array([1, 0, 0.0]), np.array([0, 1, 0.0]), np.array([0, 0, -1.0]),
                       None, None, 64, False, ortho_half=(12, 12), flat=flat)
    a = np.asarray(Image.open(io.BytesIO(png)).convert('RGB'))
    return a[h // 2, w // 2].astype(int)


def test_flat_keeps_material_colour():
    assert tuple(_px(True)) == (105, 187, 199)


def test_lit_differs():
    assert tuple(_px(False)) != (105, 187, 199)


def test_id_debug_mode_keeps_exact_colours(monkeypatch):
    # RVT_SHADE_DEBUG=id: collect() paints element ids as colours; render() must print them unlit and unblended (tools/shade_attrib.py decodes them)
    monkeypatch.setenv('RVT_SHADE_DEBUG', 'id')
    eid = 1706982
    tris = np.array([[[-10, -10, 0], [10, -10, 5], [0, 10, 0]]], float)
    col = np.array([[(eid >> 16) & 255, (eid >> 8) & 255, eid & 255]], float)
    png, w, h = render(tris, col, np.ones(1), np.array([0, 0, 50.0]), np.array([1, 0, 0.0]), np.array([0, 1, 0.0]), np.array([0, 0, -1.0]),
                       None, None, 64, False, ortho_half=(12, 12))
    r, g, b = np.asarray(Image.open(io.BytesIO(png)).convert('RGB'))[h // 2, w // 2].astype(int)
    assert (r << 16) | (g << 8) | b == eid
