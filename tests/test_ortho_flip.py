"""Parallel projection: two-sided shading must orient normals by the view direction, not by a finite eye point."""
import io
import numpy as np
from PIL import Image
from rvtsheets import shaded3d


def _centre_colour(flip, monkeypatch):
    monkeypatch.setenv('RVT_SHADE_DEBUG', 'normal'); monkeypatch.setenv('RVT_ORTHO_FLIP', flip)
    fwd = np.array([1., 1., -1.]) / 3 ** .5; right = np.array([1., -1., 0.]) / 2 ** .5; up = np.cross(right, fwd)
    c = -right * 100.0                                 # a -x facing wall 100 ft beside the view axis, eye only 10 ft away
    q = [c + np.array([0., y, z]) for y, z in ((-9, -9), (9, -9), (9, 9), (-9, 9))]
    T = np.array([[q[0], q[1], q[2]], [q[0], q[2], q[3]]])
    png, w, h = shaded3d.render(T, np.full((2, 3), 200.), np.ones(2), -10.0 * fwd, right, up, fwd, None, None, 200, False, ortho_half=(3., 3.), centre=(-100., 0.))[:3]
    return np.asarray(Image.open(io.BytesIO(png)).convert('RGB'))[h // 2 + 8, w // 2 + 3].astype(int)


def test_far_face_normal_faces_the_viewer(monkeypatch):
    assert _centre_colour('1', monkeypatch)[0] < 10     # normal -x (towards the viewer)
    assert _centre_colour('0', monkeypatch)[0] > 245    # old rule: flipped to +x (away)
