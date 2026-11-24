"""leaderless spot elevation text: Revit's PDF prints it 2.26 mm (paper) back along the reading direction from the DXF-fitted point, rotated text also
1.76 mm to the right of its reading direction (Revit 2024 PDF Snowdon Structural S102-S107)"""
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.spotplace import pdf_shift, PDF_SHIFT_FT, PDF_PERP_FT


def test_horizontal_start_aligned():
    d = PDF_SHIFT_FT * 96
    assert np.allclose(pdf_shift([10.0, 5.0], 0.0, 0, 96), [10.0 - d, 5.0])


def test_rotated_any_alignment():
    d = PDF_SHIFT_FT * 96; p = PDF_PERP_FT * 96
    for hal in (0, 2):                                   # end-aligned and negative-offset (start-aligned) rotated spots move alike
        assert np.allclose(pdf_shift([10.0, 5.0], math.pi / 2, hal, 96), [10.0 + p, 5.0 + d])


def test_switch():
    os.environ['RVT_SPOT_PDFSHIFT'] = '0'
    try: assert np.allclose(pdf_shift([10.0, 5.0], 0.0, 0, 96), [10.0, 5.0])
    finally: os.environ.pop('RVT_SPOT_PDFSHIFT')
