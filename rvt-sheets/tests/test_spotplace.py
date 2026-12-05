import math, itertools
import numpy as np
from rvtsheets.spotplace import place


def ref(a, off, Mv, ang, dirx, scale, neg_enabled=True):
    sc = scale if scale else 1
    ca, sa = math.cos(ang), math.sin(ang)
    rot = abs(ang) > 0.5
    neg = off[1] < 0 and rot and neg_enabled
    endh = off[1] < 0 and not rot and dirx < -0.5 and neg_enabled
    o0 = -off[0] if neg else off[0]
    b = np.asarray(a, float) + (Mv @ np.array([-(ca * o0 - sa * off[1]), sa * o0 + ca * off[1], off[2]]))[:2]
    if neg: b = b + np.array([1.0, 0.0]) * (0.0115 * sc) + np.array([ca, sa]) * (-0.0034 * sc)
    elif rot: b = b + np.array([-0.003, -0.0085]) * sc
    elif endh: b = b + np.array([ca, sa]) * (0.0197 * sc)
    else: b = b + np.array([ca, sa]) * (0.0115 * sc)
    return b, (0 if ((abs(ang) < 0.5 and not endh) or neg) else 2)


def test_grid_matches_reference(monkeypatch):
    monkeypatch.setenv('RVT_SPOT_SKEW', '0'); monkeypatch.setenv('RVT_SPOT_ENDH_PDF', '0'); monkeypatch.setenv('RVT_SPOT_VSKEW', '0')
    for v_ in ('RVT_SPOT_TROT', 'RVT_SPOT_ROTPOS_PDF', 'RVT_SPOT_TROT_ENDH'): monkeypatch.setenv(v_, '0')          # the base form; the skewed-beam rules have their own tests
    Mvs = [np.eye(3), np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]]), np.diag([1, -1, 1.0])]
    for Mv, ang, dirx, oy, sc, ne in itertools.product(Mvs, (0.0, math.pi / 2, -1.4399, 0.35), (1.0, -1.0, 0.1), (-0.8, 1.92, 0.0), (48, 96, None, 0), (True, False)):
        off = np.array([1.37, oy, 0.0]); a = np.array([3.0, -2.0])
        b, h = place(a, off, Mv, ang, dirx, sc, ne)
        rb, rh = ref(a, off, Mv, ang, dirx, sc, ne)
        assert np.allclose(b, rb, atol=1e-12) and h == rh and isinstance(b, np.ndarray) and b.shape == (2,)


def test_pinned(monkeypatch):
    monkeypatch.setenv('RVT_SPOT_SKEW', '1'); monkeypatch.setenv('RVT_SPOT_ENDH_PDF', '1')
    b, h = place(np.zeros(2), np.array([1.0, -0.8, 0.0]), np.eye(3), math.pi / 2, 1.0, 96)
    r_, rh_ = ref(np.zeros(2), np.array([1.0, -0.8, 0.0]), np.eye(3), math.pi / 2, 1.0, 96)
    assert h == 0 and rh_ == 0 and np.allclose(b, r_)
    b, h = place(np.zeros(2), np.array([1.0, 1.92, 0.0]), np.eye(3), 0.0, 1.0, 96)
    assert h == 0 and np.allclose(b, [-1.0 + 0.0115 * 96, 1.92])
    b, h = place(np.zeros(2), np.array([1.0, -0.8, 0.0]), np.eye(3), 0.0, -1.0, 96)
    assert h == 2 and np.allclose(b, [1.0 + (-0.0034 - 2.26 / 304.8) * 96, -0.8])


def test_skewed_text_offset_along_text(monkeypatch):
    # Snowdon Structural S107 2024 PDF: spots on 65 degree beams sit along the text by the stored offset, not mirrored in x
    ang = math.radians(65); off = np.array([1.02, -0.8, 0.0])
    monkeypatch.setenv('RVT_SPOT_SKEW', '0')
    b0, _ = place(np.zeros(2), off, np.eye(3), ang, 0.4, 96)
    monkeypatch.setenv('RVT_SPOT_SKEW', '1')
    b1, h = place(np.zeros(2), off, np.eye(3), ang, 0.4, 96)
    d_pt = (b1 - b0) / 96 * 72 * 12 * np.array([1, -1])           # view feet -> page pt (y down)
    assert h == 0 and np.allclose(d_pt, [-7.6 * 1.02 - 0.65, -1.8], atol=0.6)


def test_flat_skewed_text_offset_along_reversed_text(monkeypatch):
    # Snowdon Structural S107 2024 PDF: spots on -25 degree beams, text along the beam, offset along the reversed text direction
    ang = math.radians(-25); off = np.array([1.02, -0.8, 0.0])
    monkeypatch.setenv('RVT_SPOT_SKEW', '0')
    b0, _ = place(np.zeros(2), off, np.eye(3), ang, 0.91, 96)
    monkeypatch.setenv('RVT_SPOT_SKEW', '1')
    b1, h = place(np.zeros(2), off, np.eye(3), ang, 0.91, 96)
    d_pt = (b1 - b0) / 96 * 72 * 12 * np.array([1, -1])
    assert h == 0 and np.allclose(d_pt, [-6.2, -7.6 * 1.02 + 0.55], atol=0.3)


def test_end_aligned_right_end_at_anchor_plus_offset():
    # Snowdon S107 2024 PDF: three spots on -x beams, Revit's text right end at anchor + offset - 0.33 ft (1:96) after the PDF shift
    from rvtsheets.spotplace import pdf_shift
    for o0, want in ((2.48, 2.17), (0.35, 0.02), (0.94, 0.61)):
        b, h = place(np.zeros(2), np.array([o0, -0.8, 0.0]), np.eye(3), 0.0, -1.0, 96)
        assert h == 2 and abs(pdf_shift(b, 0.0, h, 96)[0] - want) < 0.05


def test_near_vertical_skew_offsets(monkeypatch):
    # Snowdon S107 2024 PDF, 3 spots at -82 degrees: Revit - ours along the text 18 pt per ft of offset - 34.1 pt, across -22 pt (1:96)
    ang = math.atan2(-0.991, 0.131)
    for o0, al in ((1.16, -13.2), (1.03, -15.7), (0.94, -17.1)):
        off = np.array([o0, -0.8, 0.0])
        monkeypatch.setenv('RVT_SPOT_VSKEW', '0'); b0, _ = place(np.zeros(2), off, np.eye(3), ang, 0.13, 96)
        monkeypatch.setenv('RVT_SPOT_VSKEW', '1'); b1, _ = place(np.zeros(2), off, np.eye(3), ang, 0.13, 96)
        d = (b1 - b0) * 864 / 96
        assert abs(d @ [math.cos(ang), math.sin(ang)] - al) < 0.6 and abs(d @ [-math.sin(ang), math.cos(ang)] + 22.0) < 0.6
