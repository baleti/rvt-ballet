"""RVT_SPOT_TROT: nearly horizontal leaderless spot text sits at the horizontal-case offset turned by the text angle."""
import math
import numpy as np
from rvtsheets.spotplace import place

OFF = (2.1816095976816205, -0.7975, 0.0)        # 2024 Snowdon Structural S105 spot 873526


def test_small_angle_rotates_offset(monkeypatch):
    monkeypatch.delenv('RVT_SPOT_TROT', raising=False)
    ang = math.radians(3.677)
    b0, _ = place(np.zeros(2), OFF, np.eye(3), 0.0, 1.0, 96)
    b1, _ = place(np.zeros(2), OFF, np.eye(3), ang, 1.0, 96)
    ca, sa = math.cos(ang), math.sin(ang)
    v = np.array([-OFF[0], OFF[1]])
    want = np.array([ca * v[0] - sa * v[1], sa * v[0] + ca * v[1]]) + np.array([ca, sa]) * 0.0115 * 96
    assert np.allclose(b1, want, atol=1e-9)
    assert np.allclose(b0, v + np.array([0.0115 * 96, 0.0]), atol=1e-9)


def test_off_keeps_mirrored_form(monkeypatch):
    monkeypatch.setenv('RVT_SPOT_TROT', '0')
    ang = math.radians(3.677); ca, sa = math.cos(ang), math.sin(ang)
    b, _ = place(np.zeros(2), OFF, np.eye(3), ang, 1.0, 96)
    assert np.allclose(b, np.array([-(ca * OFF[0] - sa * OFF[1]), sa * OFF[0] + ca * OFF[1]]) + np.array([ca, sa]) * 0.0115 * 96)
