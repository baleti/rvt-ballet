"""nested generic annotation of a model family (FamilySymbol m_pretaggingGNodes) drawn flat in plans (Revit 2024 PDF Snowdon Electrical
E010: wall hosted device triangles pointing at the wall)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.scene import annotation_frame


def test_wall_hosted_frame_lies_in_plan():
    # E010 device 1411657: family x -> world y, family z (face normal) -> world x
    R = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    A = annotation_frame(R, [0, 0, -1])
    assert np.allclose(A[:, 0], [0, 1, 0]) and np.allclose(A[:, 1], [1, 0, 0]) and abs(abs(A[2, 2]) - 1) < 1e-9
    apex, base = A @ [0, 0, 0], A @ [0, 0.0104, 0]          # triangle apex on the face, base away from it along the normal
    assert base[0] > apex[0] and abs(base[2]) < 1e-12


def test_plan_facing_family_keeps_frame():
    R = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    assert np.allclose(annotation_frame(R, [0, 0, -1]), R)
