"""RVT_SPOT_ROTPOS_PDF: rotated leaderless spot text with a positive offset y (not the neg branch) moves 2.9 pt left of its reading
direction and 2.0 pt back along it (2024 Snowdon Structural S102 vertical spots: ours were 2.9 pt right and 2.0 pt further up on the Revit PDF
for all 26, along-text offsets 1.62 .. 2.96 ft)."""
import math
import numpy as np
from rvtsheets.spotplace import place

PT = 96 / 864.0          # one paper pt in view feet at 1/8" = 1'-0"


def test_vertical_positive_offset_constant(monkeypatch):
    for o0 in (1.62, 2.12, 2.96):
        off = (o0, 1.92, 0.0)
        monkeypatch.setenv('RVT_SPOT_ROTPOS_PDF', '0')
        b0, h0 = place(np.zeros(2), off, np.eye(3), math.pi / 2, 0.0, 96)
        monkeypatch.delenv('RVT_SPOT_ROTPOS_PDF')
        b1, h1 = place(np.zeros(2), off, np.eye(3), math.pi / 2, 0.0, 96)
        assert h0 == h1
        # measured on the Revit PDF: ours (old) - Revit = +2.9 pt in x (right), +2.0 pt up (along the upward reading direction)
        assert np.allclose(b1 - b0, np.array([-2.9, -2.0]) * PT, atol=1e-9)


def test_neg_branch_unchanged(monkeypatch):
    off = (1.02, -0.8, 0.0)        # S105 vertical spot 873518 (neg branch, where pdf_shift's perpendicular was fitted)
    monkeypatch.setenv('RVT_SPOT_ROTPOS_PDF', '0')
    b0, _ = place(np.zeros(2), off, np.eye(3), math.pi / 2, 0.0, 96)
    monkeypatch.delenv('RVT_SPOT_ROTPOS_PDF')
    b1, _ = place(np.zeros(2), off, np.eye(3), math.pi / 2, 0.0, 96)
    assert np.allclose(b0, b1)
