"""Geometry for measuring dimension references and drawing their marks."""
import math

import numpy as np


def current_face(centre, half, stored, tol=1e-3, max_drift=0.25):
    """Return the nearest face if its drift is allowed, otherwise None.

    Ties select the lower face. Nonpositive thickness, drift at or below
    tol, and drift above min(max_drift, 0.9 * half) do not move the point.
    """
    if half <= 0:
        return None
    face = min((centre - half, centre + half), key=lambda x: abs(x - stored))
    drift = abs(face - stored)
    if tol < drift <= min(max_drift, 0.9 * half):
        return float(face)
    return None


def remeasured_value(positions, i):
    """Return the absolute span of refs i and i+1 in stored order."""
    return abs(positions[i + 1] - positions[i])


def tick_primitives(mark, point, inward, scale, pen, eid):
    """Build a linear dimension mark in the witness intersection's local frame."""
    if not mark or mark['size'] <= 0:
        return []
    kind = mark['tick']
    length = mark['size'] * scale
    along = inward * length
    across = np.array([-along[1], along[0]])
    common = {'elem': eid, 'part': 'arrow'}

    def stroke(points):
        return dict(common, t='line', pts=np.asarray(points).tolist(), style=pen, layer='annotation')

    def surface(points):
        return dict(common, t='fill', loops=[np.asarray(points).tolist()], color=pen['rgb'], layer='annotation_fill')

    if kind == 0:  # Diagonal. Size is the projection on either axis.
        half = (along + across) / 2
        return [stroke([point - half, point + half])]
    if kind == 7:  # Heavy end
        start = point - along / 2 if mark['centered'] else point
        return [stroke([start, start + along])]
    if kind in (3, 11):  # Dot or target
        theta = np.linspace(0, 2 * math.pi, 33)
        ring = [point + (along * math.cos(t) + across * math.sin(t)) / 2 for t in theta]
        if kind == 11:
            return [stroke(ring), stroke([point - along / 2, point + along / 2]),
                    stroke([point - across / 2, point + across / 2])]
        return [surface(ring) if mark['filled'] else stroke(ring)]
    tip = point - along / 2 if mark['centered'] else point
    if kind in (8, 9):  # Arrow or triangle
        wing = across * math.tan(mark['ang'] / 2)
        points = [tip + along + wing, tip, tip + along - wing]
    elif kind == 10:  # Box
        points = [tip - across / 2, tip + across / 2,
                  tip + along + across / 2, tip + along - across / 2]
    else:
        return []
    if mark['filled']:
        return [surface(points)]
    if mark['closed'] or kind in (9, 10):
        points.append(points[0])
    return [stroke(points)]
