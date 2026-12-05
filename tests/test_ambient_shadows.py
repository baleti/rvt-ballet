"""RVT_AMBIENT_SHADOWS: a perspective 3D view with m_shadows.m_ambientShadows 1 darkens what neighbouring geometry stands in front of (screen-space
ambient occlusion on the depth buffer). Revit 2024 PDF Snowdon Site G100 'Cover Sheet View' (Consistent Colors): paper-material trees with a flat
colour of 231 print 159-217 grey, darkest where other trees stand in front; a plain tilted plane is not darkened."""
import io, os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import shaded3d


def quad(a, b, c, d): return [[a, b, c], [a, c, d]]


GROUND = quad([-50, 10, 0], [50, 10, 0], [50, 120, 0], [-50, 120, 0])      # a floor seen at a slant
BOX = quad([-4, 38, 0], [4, 38, 0], [4, 38, 8], [-4, 38, 8]) + quad([-4, 38, 8], [4, 38, 8], [4, 46, 8], [-4, 46, 8])     # front and top of a block on it


def img(tris, ao):
    T = np.asarray(tris, float); C = np.full((len(T), 3), 231.0); A = np.ones(len(T))
    eye = np.array([0.0, 0.0, 12.0]); fwd = np.array([0.0, 1.0, -0.35]); fwd /= np.linalg.norm(fwd)
    right = np.array([1.0, 0.0, 0.0]); up = np.cross(right, fwd)
    png, w, h = shaded3d.render(T, C, A, eye, right, up, fwd, 0.5, 0.35, 300, True, sky=((255, 255, 255), (255, 255, 255)), flat=True, ao=ao)
    return np.asarray(Image.open(io.BytesIO(png)).convert('L')).astype(int)


def test_plane_alone_not_darkened(monkeypatch):
    monkeypatch.delenv('RVT_AO', raising=False); monkeypatch.delenv('RVT_SHADE_DEBUG', raising=False)
    a, b = img(GROUND, False), img(GROUND, True)
    assert np.abs(a - b).max() <= 1


def test_ground_next_to_block_darkened(monkeypatch):
    monkeypatch.delenv('RVT_AO', raising=False); monkeypatch.delenv('RVT_SHADE_DEBUG', raising=False)
    a, b = img(GROUND + BOX, False), img(GROUND + BOX, True)
    assert (a == 231).sum() > 1000                     # flat colour without the shadows
    assert ((b < 215) & (a == 231)).sum() > 200          # ground around / behind the block darkened

