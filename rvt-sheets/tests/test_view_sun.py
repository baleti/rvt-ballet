"""ortho 3D views with lighting on: face colour = material x (0.74 + k max(0, n.L)), L fixed to the camera, k = 0.337 + 0.0062 x sunlight
intensity (Revit 2022 PDFs rst_basic S202 'Structure 3D box Wall' sun 30 / S001 'Structure (Complete)' sun 73; S202 R .840 -> .942)"""
import os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import shaded3d


def _drawer(lighting, sun):
    rec = {'fields': {'m_pViewDisplayMgr': {'obj': {'m_lighting': lighting, 'm_lights': {'m_sunlightIntensity': sun, 'm_ambientLightIntensity': 0}}}}}
    return types.SimpleNamespace(f=types.SimpleNamespace(rec=lambda vid: rec))


def test_model_only_with_lighting_on(monkeypatch):
    assert shaded3d.view_sun_model(_drawer(0, 30), 1) is None
    L, a, k = shaded3d.view_sun_model(_drawer(1, 30), 1)
    assert a == 0.74 and abs(k - (0.337 + 0.186)) < 1e-9
    monkeypatch.setenv('RVT_VIEW_SUN', '0')
    assert shaded3d.view_sun_model(_drawer(1, 30), 1) is None


def _shade(n_cam, sun):
    """shade factor of a face with camera-frame normal (right, up, toward eye) under the model, from Revit's S202 camera"""
    R = np.array([0.707, -0.707, 0]); U = np.array([0.408, 0.408, 0.816]); F = np.array([0.577, 0.577, -0.577])
    n = n_cam[0] * R + n_cam[1] * U - n_cam[2] * F
    L, a, k = shaded3d.view_sun_model(_drawer(1, sun), 1)
    Lw = L[0] * R + L[1] * U - L[2] * F; Lw /= np.linalg.norm(Lw)
    return a + k * max(0.0, float(n @ Lw) / np.linalg.norm(n))


def test_revit_face_ratios():
    # measured Revit / material colour ratios of the concrete (188, 192, 174) faces
    for n, sun, obs in (((.71, -.40, .58), 30, 1.09), ((.13, -.57, .81), 30, .915), ((-.70, -.41, .58), 30, .735), ((0, .82, .57), 30, 1.13),
                        ((.69, -.19, .70), 73, 1.35), ((-.72, -.19, .67), 73, .745), ((.11, -.26, .96), 73, 1.26)):
        assert abs(_shade(np.array(n), sun) - obs) < 0.055, (n, sun, obs, _shade(np.array(n), sun))
