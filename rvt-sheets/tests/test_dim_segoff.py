"""dimension segment text dragged by m_offset (Revit 2024 PDF Snowdon Structural S600)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import seg_text_offset


def test_offset_along_and_across():
    d = np.array([0.0, -1.0]); n = np.array([-d[1], d[0]])
    assert np.allclose(seg_text_offset({'m_offset': [-0.178, 0.107]}, d, n), [0.107, 0.178])
    assert np.allclose(seg_text_offset({'m_offset': [0.0, 0.087]}, d, n), [0.087, 0.0])
    assert np.allclose(seg_text_offset({}, d, n), [0, 0]) and np.allclose(seg_text_offset({'m_offset': None}, d, n), [0, 0])
