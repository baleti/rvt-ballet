"""rich text line pitch from the stored text height only when plausible for the font (svg.tbx_pitch_ok), pinned to Revit PDF/PNG measurements"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.svg import tbx_pitch_ok

PT = 25.4 / 72


def test_residential_arial_block_keeps_stored_pitch(monkeypatch):
    monkeypatch.delenv('RVT_TB_TBXPITCH', raising=False)
    assert tbx_pitch_ok(13.9 * PT, 12.5 * PT, 'Arial')            # Revit prints 14.0 pt


def test_snowdon_trebuchet_block_rejects_stored_pitch(monkeypatch):
    monkeypatch.delenv('RVT_TB_TBXPITCH', raising=False)
    assert not tbx_pitch_ok(18.9 * PT, 12.5 * PT, 'Trebuchet MS')  # Revit prints 15.7 pt = line_pitch('Trebuchet MS')


def test_switch(monkeypatch):
    monkeypatch.setenv('RVT_TB_TBXPITCH', '1'); assert tbx_pitch_ok(99.0, 1.0, 'Arial')
    monkeypatch.setenv('RVT_TB_TBXPITCH', '0'); assert not tbx_pitch_ok(1.12, 1.0, 'Arial')
