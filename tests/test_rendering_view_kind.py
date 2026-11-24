"""rendering views are drawn on sheets (their ImageInstance), not replaced by a placeholder"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.compose import drawn_kinds


def test_rendering_is_drawn(monkeypatch):
    monkeypatch.delenv('RVT_RENDERING_VIEW', raising=False)
    assert 'rendering' in drawn_kinds() and 'plan' in drawn_kinds()
    monkeypatch.setenv('RVT_RENDERING_VIEW', '0')
    assert 'rendering' not in drawn_kinds()
