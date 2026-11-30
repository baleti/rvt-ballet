"""Text placement for a leaderless spot elevation in the view frame."""

import math
import os

import numpy as np


def place(a, off, Mv, ang, dirx, scale, neg_enabled=True):
    """Return the text origin in view feet and alignment (0=start, 2=end).

    a is a (2,) point in view feet, off is the (3,) stored text offset,
    and Mv is the (3, 3) model-to-view matrix. ang is the text angle in
    radians; dirx is the picked beam direction's view-frame x component.
    scale is the view scale (96 means 1/8 inch = 1 foot); 0 or None means 1.
    neg_enabled enables the negative-offset placement adjustments.
    """
    sc = scale or 1
    ca, sa = math.cos(ang), math.sin(ang)
    rot = abs(ang) > 0.5
    neg = off[1] < 0 and rot and neg_enabled
    endh = off[1] < 0 and not rot and dirx < -0.5 and neg_enabled
    o0 = -off[0] if neg else off[0]
    # clearly skewed rotated text (0.2 < |cos| < 0.98; near-vertical -82.5 deg keeps the DXF-fitted form): Revit 2024 PDF of Snowdon Structural S107 puts the along-text offset along the text, not mirrored
    # in x (10 spots at 65 degrees: our error -7.5 pt per ft of offset in x, constant -0.65 / -1.8 pt): RVT_SPOT_SKEW=0 keeps the mirrored form
    skew = rot and 0.2 < abs(ca) < 0.98 and os.environ.get('RVT_SPOT_SKEW', '1') == '1'
    mx = -1.0 if skew else 1.0
    vskew = neg and 0.02 < abs(ca) <= 0.2 and os.environ.get('RVT_SPOT_VSKEW', '1') == '1'
    # skewed beam with near-horizontal text (0.2 < |sin| < 0.9, Snowdon S107 beams at -25 degrees): Revit 2024 PDF puts the along-text offset
    # along the reversed text direction too, so the y term flips (our error -7.5 pt per ft of offset in y, constant -6.2 / +0.55 pt)
    fskew = (not rot) and 0.2 < abs(sa) < 0.9 and os.environ.get('RVT_SPOT_SKEW', '1') == '1'
    my = -1.0 if fskew else 1.0
    trot = os.environ.get('RVT_SPOT_TROT', '1')
    # nearly horizontal text (not rot, not end-aligned, |sin| < 0.2): Revit's offset is the horizontal-case offset (-o0, off1) turned by the text
    # angle; the mirrored form put 2024 Snowdon Structural S105 spot 873526 (3.7 deg) at (2 sa off1, 2 sa o0) = (-0.9, -2.5) pt predicted, (-1.0, -3.2)
    # measured. RVT_SPOT_TROT=0: mirrored form (old); 2: also for the skewed range (tried: no word change on S104-S107)
    tr_ = (not rot) and not endh and ((trot == '1' and abs(sa) < 0.2) or trot == '2')
    if tr_:
        fskew = False
        b = np.asarray(a, dtype=float) + (Mv @ np.array([-ca * o0 - sa * off[1], -sa * o0 + ca * off[1], off[2]]))[:2]
    else:
        b = np.asarray(a, dtype=float) + (
            Mv @ np.array([
                -(mx * ca * o0 - sa * off[1]),
                my * sa * o0 + ca * off[1],
                off[2],
            ])
        )[:2]
    if neg:
        b += np.array([1, 0]) * (0.0115 * sc) + np.array([ca, sa]) * (-0.0034 * sc)
        if skew: b += np.array([-0.65, 1.8]) / 72 / 12 * sc        # page pt (x right, y down) -> view feet (y up)
        if vskew:
            # near-vertical skewed text (0.02 < |cos| <= 0.2, S107 beams at -82 deg): Revit 2024 PDF error along the text 2 x offset - 34.1 pt and
            # -22 pt across it (3 spots, offsets 0.94-1.16 ft): the along-text offset is not mirrored, constants fitted on that sheet
            b += np.array([ca, sa]) * (2.0 * off[0] - 34.1 / 864.0 * sc) + np.array([-sa, ca]) * (-22.0 / 864.0 * sc)
    elif rot:
        b += np.array([-0.003, -0.0085]) * sc
        if os.environ.get('RVT_SPOT_ROTPOS_PDF', '1') == '1':
            # rotated text with a positive offset y (not the neg branch): 2024/25/26 Snowdon Structural S102, 26 vertical spots (offset y +1.92 ft,
            # along-text 1.62 .. 2.96 ft): Revit PDF prints the text 2.9 pt left of its reading direction's right side and 2.0 pt back along it,
            # the same for every along-text offset (a constant, not offset-proportional); pdf_shift's perpendicular was fitted on the neg branch (S105)
            b += np.array([ca, sa]) * (-2.0 / 864.0 * sc) + np.array([sa, -ca]) * (-2.9 / 864.0 * sc)
    elif endh and os.environ.get('RVT_SPOT_ENDH_PDF', '1') == '1':
        # end-aligned text on a beam running along -x: Revit 2024 PDF of Snowdon S107 (3 spots, offsets 0.35 / 0.94 / 2.48 ft) puts the text's
        # right end at anchor + offset - 0.0034 x scale, i.e. the along-text offset NOT mirrored; the constant absorbs pdf_shift (2.26 mm back)
        if trot != '0' and os.environ.get('RVT_SPOT_TROT_ENDH', '1') == '1' and abs(sa) > 1e-6:
            # rotated end-aligned text: the horizontal end-aligned offset (o0, off1) turned by the text angle (2024 Snowdon Structural S104
            # spots 871751 / 871753 at 24.5 deg: the mirrored / skew-flipped form was off by (2 sa off1, -2 sa o0) = (0.69, 0.91) ft measured)
            b = np.asarray(a, dtype=float) + (Mv @ np.array([ca * o0 - sa * off[1], sa * o0 + ca * off[1], off[2]]))[:2]
        else:
            b += (Mv @ np.array([2.0 * ca * o0, 0.0, 0.0]))[:2]          # x term -(ca o0) becomes +(ca o0)
        b += np.array([ca, sa]) * ((-0.0034 - 2.26 / 304.8) * sc)
    elif endh:
        b += np.array([ca, sa]) * (0.0197 * sc)
    else:
        b += np.array([ca, sa]) * (0.0115 * sc)
        if fskew: b += np.array([-6.2, -0.55]) / 72 / 12 * sc
    halign = 0 if ((abs(ang) < 0.5 and not endh) or neg) else 2
    return b, halign


PDF_SHIFT_FT = 2.26 / 304.8      # paper feet
PDF_PERP_FT = 1.76 / 304.8


def pdf_shift(b, ang, halign, scale):
    """leaderless spot text moved 2.26 mm (paper) back against the direction it extends from its anchor: the offsets above were fitted on
    Revit's DXF insertion points, Revit's PDF prints the text that much nearer (Snowdon Structural S107 2024 PDF: 23 horizontal spots +6 pt,
    10 rotated end-aligned -6 pt along the text). RVT_SPOT_PDFSHIFT=0 disables."""
    import os
    if os.environ.get('RVT_SPOT_PDFSHIFT', '1') != '1': return b
    d = np.array([math.cos(ang), math.sin(ang)]) * (1.0 if (halign == 0 and abs(ang) < 0.5) else -1.0)
    out = np.asarray(b, dtype=float) - d * PDF_SHIFT_FT * (scale or 1)
    if abs(ang) > 0.5 and os.environ.get('RVT_SPOT_PDFPERP', '1') == '1':      # rotated text: also 1.76 mm to the right of its reading direction (S105 2024 PDF: vertical spots 5 pt)
        out = out + np.array([math.sin(ang), -math.cos(ang)]) * PDF_PERP_FT * (scale or 1)
    return out
