"""orthographic shaded 3D views get a filled image under their edges (Revit 2022 PDF rme_basic M601 isometric: R .55 -> .94)"""
import os, sys, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import shaded3d


def _setup(monkeypatch, persp=False, bounds=((10, 2), (8, 4), (0, 0))):
    seen = {}
    monkeypatch.setattr(shaded3d, 'render', lambda *a, **k: (seen.update(k), (b'png', 10, 10))[1])
    T = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    cam = (np.zeros(3), np.eye(3)[0], np.eye(3)[1], -np.eye(3)[2], {'bounds': [list(b) for b in bounds]} if bounds else {}, persp)
    monkeypatch.setattr(shaded3d, 'collect', lambda d, vid, m: (T, np.full((1, 3), 200.0), np.ones(1), cam, None))
    D = type('D', (), {})(); D.doc = {'views': {5: {'kind': '3d'}}}; D.stats = collections.Counter()
    return D, seen


def test_crop_bounds_rect(monkeypatch):
    D, seen = _setup(monkeypatch)
    r = shaded3d.ortho3d_image(D, 5, 100)
    assert seen['ortho_half'] == (4.0, 2.0) and seen['centre'] == (6.0, 6.0) and r[3] == (2.0, 4.0, 10.0, 8.0)
    assert seen['sky'] == ((255, 255, 255), (255, 255, 255))


def test_uncropped_uses_given_rect_and_perspective_is_skipped(monkeypatch):
    D, seen = _setup(monkeypatch, bounds=None)
    r = shaded3d.ortho3d_image(D, 5, 100, rect=(-1.0, -2.0, 3.0, 4.0))
    assert seen['ortho_half'] == (2.0, 3.0) and seen['centre'] == (1.0, 1.0)
    D, seen = _setup(monkeypatch, persp=True)
    assert shaded3d.ortho3d_image(D, 5, 100) is None


def test_lighten_png():
    import io
    from PIL import Image
    bio = io.BytesIO(); Image.new('RGBA', (2, 1), (55, 155, 255, 255)).save(bio, 'PNG')
    out = Image.open(io.BytesIO(shaded3d.lighten_png(bio.getvalue(), 0.45))).convert('RGBA').getpixel((0, 0))
    assert out[:3] == (165, 210, 255) and out[3] == 255          # 255 - 200 x 0.45 = 165 (rme M601 ducts: Revit 190 where we drew 85)
    assert shaded3d.lighten_png(b'not a png', 0.45) == b'not a png'
