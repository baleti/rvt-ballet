"""Choose the head end of a datum line in view coordinates."""

import os

import numpy as np


def order_ends(uv0, uv1, cls, view_kind, grid_ext, has_extent, on_x,
               xvec_z, gridnorth=False, xflip=True, head_dir=None):
    """Return independent float arrays (head end, other end).

    uv0 and uv1 are (2,) line ends in view coordinates, with y up.
    Only cls='Grid' is reordered; other classes behave like 'Level'.
    grid_ext preserves ends fixed by per-view / 3D extents, while
    has_extent indicates a stored per-view extent record. on_x means
    the line runs along the datum surface's xVec; xvec_z is its z component.
    head_dir: optional (2,) view-space direction (the datum surface normal x up, projected): plan grids without an extent record put the head at the end
    lying in that direction (Snowdon 2024 / 2026 grids, Facades, the 2024 and 2026 oracle scenes), replacing the xVec rules below.
    """
    uv0 = np.array(uv0, dtype=float, copy=True)
    uv1 = np.array(uv1, dtype=float, copy=True)

    if grid_ext:
        return uv0, uv1
    if cls == 'Level' and view_kind == 'section' and not has_extent and uv1[0] < uv0[0] - 1e-9 and os.environ.get('RVT_LEVEL_RIGHT_DEFAULT', '1') == '1':
        # a level without a per-view extent record heads at the right end of a section / elevation (2022 rme E101 'Power Riser - East': Level 2
        # runs along its xVec, which points left, and printed its head between the viewports; Revit heads it right like Levels 1 / 3)
        uv0, uv1 = uv1, uv0
    elif cls == 'Grid' and view_kind == 'section' and uv0[1] < uv1[1]:
        uv0, uv1 = uv1, uv0

    if cls == 'Grid' and not has_extent and view_kind == 'plan' and head_dir is not None and float(np.linalg.norm(head_dir)) > 0.5:
        if float((uv1 - uv0) @ np.asarray(head_dir, float)) > 1e-9:
            uv0, uv1 = uv1, uv0
    elif cls == 'Grid' and not has_extent and view_kind == 'plan':
        dv = uv1 - uv0
        if (abs(dv[1]) >= abs(dv[0])
                and uv0[1] < uv1[1]
                and (not on_x or gridnorth)
                and not (xflip and xvec_z < -0.9)):
            uv0, uv1 = uv1, uv0

    return uv0, uv1


def level_head_ends(uv0, uv1, bits, use_bits=True):
    """Head ends of a level line in one view from ExtentElem.m_endBubbleOverrides.
    Default: one head at uv1. Bit 3 (8) hides that default head, bit 0 (1) adds a head at uv0.
    Evidence: 2024 Snowdon Plumbing P303 riser sections, the same levels in three views:
    bits 9 -> head at the left end only, bits 8 -> no head, bits 48 / none -> right end only (Revit PDF)."""
    uv0 = np.asarray(uv0, float); uv1 = np.asarray(uv1, float)
    if not use_bits: return [(uv1, uv1 - uv0)]
    b = int(bits or 0)
    ends = [] if b & 8 else [(uv1, uv1 - uv0)]
    if b & 1: ends.append((uv0, uv0 - uv1))
    return ends
