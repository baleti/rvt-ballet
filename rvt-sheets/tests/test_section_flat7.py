"""display style 7 (Consistent Colors): faces keep their material colour whatever their orientation (2022 rst_basic S201 'Longitudinal Section':
Revit 247 / 127 on steel / stud faces where the headlight printed 214 / 111)"""
import io
import numpy as np
from PIL import Image
from rvtsheets import shaded3d


def _img(flat):
    tri = np.array([[[0, 0, 0], [1, 0, 0.8], [0, 1, 0]]], float)          # tilted away from the viewer
    png, w, h = shaded3d.render(tri, np.array([[247.0, 247.0, 247.0]]), np.ones(1), np.array([0.3, 0.3, 10.0]), np.array([1.0, 0, 0]),
                                np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), None, None, 20, False, ortho_half=(1, 1), sky=((255, 255, 255), (255, 255, 255)),
                                sun=(0.0, 0.0, 1.0), flat=flat)
    a = np.asarray(Image.open(io.BytesIO(png)).convert('L')); return int(a[a < 255].min())


def test_flat_keeps_material_colour():
    assert _img(True) == 247
    assert _img(False) < 240
