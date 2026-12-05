"""beam system tags: perpendicular to the held beams, 'model' orientation rotates relative to the beam system (Revit 2024 PDF Snowdon S107)"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import bst_angle


def test_perpendicular_and_model_rotation():
    d = (math.cos(math.radians(65.5)), math.sin(math.radians(65.5)))
    assert abs(math.degrees(bst_angle(d, {'m_orientation': 2, 'm_rotationAngle': 0.0})) + 24.5) < 1e-6
    assert abs(math.degrees(bst_angle((0.0, 1.0), {'m_orientation': 0}))) < 1e-6           # N-S joists: horizontal text
    assert abs(math.degrees(bst_angle((1.0, 0.0), {})) - 90) < 1e-6                         # beams along x: vertical text
    assert abs(math.degrees(bst_angle((0.0, 1.0), {'m_orientation': 2, 'm_rotationAngle': math.pi / 4})) - 45) < 1e-6
