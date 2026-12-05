"""dimension value / suffix separator (Revit 2024 PDF Snowdon Structural S600)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import suffix_sep


def test_sep():
    assert suffix_sep('1 1/2"', {'m_suppressSpaces': 0}) == ' '
    assert suffix_sep('1/2"', {}) == ''
    assert suffix_sep('1 1/2"', {'m_suppressSpaces': 1}) == ''
