"""RVT_EDGE_CLAMP: Revit 2020 / 2021 sheet image export draws the right / bottom edge frame in the image's last pixel (SVG.edge_clamp)."""
import os
from rvtsheets.svg import SVG
from rvtsheets.decode import FT_MM
from rvtsheets import compose

PX = 25.4 / 150


def _svg():
    return SVG((0.0, 0.0, 840 / FT_MM, 594 / FT_MM))          # an A1 sheet (840 x 594 mm), sheet feet


def test_edge_points_move_one_pixel_inside():
    s = _svg(); s.edge_clamp()
    x, y = s.P((840 / FT_MM, 0.0))                             # bottom right corner of the frame
    assert abs(x - (840 - PX)) < 1e-6 and abs(y - (594 - PX)) < 1e-6


def test_interior_and_left_top_unchanged():
    s = _svg(); s.edge_clamp()
    x, y = s.P((0.0, 594 / FT_MM))                             # top left corner: centre of pixel 0
    assert abs(x - PX / 2) < 1e-9 and abs(y - PX / 2) < 1e-9
    x, y = s.P((420 / FT_MM, 300 / FT_MM))
    assert abs(x - 420) < 1e-9 and abs(y - 294) < 1e-9


def test_off_by_default_on_svg():
    x, _ = _svg().P((840 / FT_MM, 0.0))
    assert abs(x - 840) < 1e-9


def test_switch(monkeypatch):
    monkeypatch.setenv('RVT_EDGE_CLAMP', '1'); assert compose.edge_clamp_on(None)
    monkeypatch.setenv('RVT_EDGE_CLAMP', '0'); assert not compose.edge_clamp_on('x.rvt')
    monkeypatch.setenv('RVT_EDGE_CLAMP', 'auto'); assert not compose.edge_clamp_on(None)
