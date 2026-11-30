"""dimension centreline symbol 'CL' (Revit 2024 PDF Snowdon Structural S600): readable along the dimension line, centred on the witness line"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import annot


def _rtf(t):
    return [ord(c) for c in '{\\rtf1 ' + t + '}']


def test_cl_layout():
    A = annot.Annotations.__new__(annot.Annotations)
    A.doc = {'text_types': {7: {'font': 9}}, 'fonts': {9: {'size': 3 / 32 / 12, 'name': 'Arial'}}}
    import rvtsheets.gfx as g
    texts = [{'rtf': 'C', 'origin': [-0.00487, 0.01087, 0], 'type': 7}, {'rtf': 'L', 'origin': [-0.00201, 0.00796, 0], 'type': 7}]
    orig = g.rtf_text
    g.rtf_text = lambda r: r
    try:
        out = A.centerline_symbol(texts, np.array([0.0, 0.0]), np.array([1.0, 0.0]), np.array([0.0, -1.0]), 1.0, 1)
    finally:
        g.rtf_text = orig
    assert [p['text'] for p in out] == ['C', 'L']
    assert np.allclose(out[0]['x'], [0, 1])                 # dimension line runs -y: text reads up
    c = np.array(out[0]['origin']) + np.array([-1, 0]) * annot.BASE_BOTTOM_EM * out[0]['size'] / 0.72   # back to the baseline
    assert abs(c[0] - (annot.Annotations.CL_OUT - 0.01087)) < 1e-9 and abs(c[1] - (-0.00487)) < 1e-9
    off = np.array(out[1]['origin']) - np.array(out[0]['origin'])
    assert np.allclose(off, [-(0.00796 - 0.01087), -0.00201 + 0.00487])    # 'L' right of / above 'C' on the sheet like Revit's chars (+2.5, -2.5 pt PDF)
