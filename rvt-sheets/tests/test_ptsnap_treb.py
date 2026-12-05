"""Revit PDF type sizes: Trebuchet MS exact half points move up from 30 pt (3/8" 37.5 -> 38.0, Snowdon 2024-26 title blocks), Arial from 45 pt"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import revit_pt

MM = 25.4 / 72


def test_trebuchet_and_arial(monkeypatch):
    assert abs(revit_pt(37.5 * MM, 'Trebuchet MS') / MM - 38.0) < 1e-6
    assert abs(revit_pt(37.5 * MM, 'Arial') / MM - 37.5) < 1e-6
    assert abs(revit_pt(25.0 * MM, 'Trebuchet MS') / MM - 25.0) < 1e-6      # 1/4" stays (Snowdon: 66 of 66)
    assert abs(revit_pt(62.5 * MM, 'Trebuchet MS') / MM - 63.0) < 1e-6
    assert abs(revit_pt(37.5 * MM) / MM - 37.5) < 1e-6
    monkeypatch.setenv('RVT_PTSNAP_TREB30', '0'); assert abs(revit_pt(37.5 * MM, 'Trebuchet MS') / MM - 37.5) < 1e-6
