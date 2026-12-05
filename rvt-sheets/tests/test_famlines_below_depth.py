"""plan family curves wholly below the view depth are not drawn (rme 2023 E201 linear pendants under Level 2)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import family_lines_below_depth as F


def test_rule(monkeypatch):
    assert F('plan', False, 0.0, [-0.98, -1.97])
    assert not F('plan', False, 0.0, [-0.98, 0.2])           # reaches into the range
    assert not F('plan', True, 0.0, [-0.98, -1.97])          # ceiling plans: other depth sense
    assert not F('section', False, 0.0, [-5, -6])
    assert not F('plan', False, None, [-5]) and not F('plan', False, -1e9, [-5])
    monkeypatch.setenv('RVT_FAMLINES_BELOW_DEPTH', '0'); assert not F('plan', False, 0.0, [-0.98])
