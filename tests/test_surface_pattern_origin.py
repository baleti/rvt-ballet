"""model patterns on a sloped face are anchored at the world origin in FACE coordinates (Residential 2020 A-4 roofs: P .825 -> .912)"""
import math, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtsheets.viewdraw import face_origin


def _roof(p, d):
    """elevation view (u = x, v = z, w = -y towards the eye); roof plane rising away from the viewer at pitch p, d = its distance from the origin"""
    a1 = np.array([1.0, 0.0, 0.0]); a2 = np.array([0.0, math.sin(p), -math.cos(p)])       # horizontal, up-slope (away from the eye)
    nrm = np.cross(a1, a2); x_on = nrm * d
    M = np.array([[a1[0], a2[0]], [a1[1], a2[1]]]); return a1, a2, x_on, M


def test_hatch_coords_minus_origin_are_face_coords():
    p = math.radians(26.565); a1, a2, x_on, M = _roof(p, 7.3)
    x0 = np.array([-3.0, 1.5, 2.0])                       # world origin in view coordinates
    Mi = np.linalg.inv(M); o = face_origin(Mi, (a1, a2), x_on + 0.4 * a1 + 1.1 * a2, x0)
    for s, t in ((0.0, 0.0), (2.5, -1.0), (-4.0, 3.3)):
        x = x_on + s * a1 + t * a2                        # a point of the face
        h = Mi @ x[:2]                                    # where the hatch sees it
        assert np.allclose(h - o, [a1 @ (x - x0), a2 @ (x - x0)])


def test_any_face_point_gives_the_same_origin():
    p = math.radians(40); a1, a2, x_on, M = _roof(p, -2.0); Mi = np.linalg.inv(M); x0 = np.array([5.0, -1.0, 0.5])
    o1 = face_origin(Mi, (a1, a2), x_on, x0); o2 = face_origin(Mi, (a1, a2), x_on + 3 * a1 - 2 * a2, x0)
    assert np.allclose(o1, o2)


def test_old_rule_was_off_by_d_cot_p():
    """with the world origin at the view origin, the old rule anchored the pattern at hatch (0, 0); the right anchor is d * cot(p) away along the slope"""
    p = math.radians(26.565); a1, a2, x_on, M = _roof(p, 7.3); Mi = np.linalg.inv(M); x0 = np.zeros(3)
    assert abs(face_origin(Mi, (a1, a2), x_on, x0)[1]) > 1.0
