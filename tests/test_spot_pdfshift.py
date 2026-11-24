"""leaderless spot elevation text sits 2.26 mm (paper) nearer its anchor than the DXF-fitted offsets put it (Revit 2024 PDF Snowdon Structural S102-S107)"""
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.spotplace import pdf_shift, PDF_SHIFT_FT


def test_shift_against_text_extension():
    d = PDF_SHIFT_FT * 96
    assert np.allclose(pdf_shift([10.0, 5.0], 0.0, 0, 96), [10.0 - d, 5.0])                 # start-aligned horizontal: back to the left
    assert np.allclose(pdf_shift([10.0, 5.0], math.pi / 2, 2, 96), [10.0, 5.0 + d])        # end-aligned rotated text: forward along its direction
    os.environ['RVT_SPOT_PDFSHIFT'] = '0'
    try: assert np.allclose(pdf_shift([10.0, 5.0], 0.0, 0, 96), [10.0, 5.0])
    finally: os.environ.pop('RVT_SPOT_PDFSHIFT')
