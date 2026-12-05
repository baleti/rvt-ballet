"""static family text wraps at its stored line width (Revit 2024 PDF Snowdon Structural S600 detail item note)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import symtext_wrap

T = 'Use the Global Parameter "Turn off for Plot" to hide all the alignment lines in the detail box:'


def test_wraps_at_width():
    font = {'size': 3 / 32 / 12, 'name': 'Arial'}
    out = symtext_wrap(T, {'width': 0.4}, font, {}, 1.0)
    assert '\n' in out and out.replace('\n', ' ') == T
    assert symtext_wrap(T, {'width': 0.4, 'nowrap': 1}, font, {}, 1.0) == T
    assert symtext_wrap(T, {}, font, {}, 1.0) == T
