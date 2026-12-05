"""Structural Framing usage subcategories (Girder, Joist, ...) style members only at Coarse; Medium / Fine use the category pens"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import usage_gs

DOC = {'gstyles': {19919: {'cat': -2001322}, 157: {'cat': -2001320}, 1435: {'cat': 1434}}}


def test_usage_gs(monkeypatch):
    assert usage_gs(19919, 3, DOC) is None and usage_gs(19919, 2, DOC) is None
    assert usage_gs(19919, 1, DOC) == 19919                 # coarse keeps the usage pen
    assert usage_gs(157, 3, DOC) == 157 and usage_gs(1435, 3, DOC) == 1435 and usage_gs(None, 3, DOC) is None
    monkeypatch.setenv('RVT_FRAMING_USAGE_COARSE', '0'); assert usage_gs(19919, 3, DOC) == 19919
