"""PathOfTravel vertices from its m_curveLoop (synthetic record, no model file)."""
import numpy as np
from rvtsheets.viewdraw import pot_points


def _line(o, d, a, b):
    return {"handle": 3, "ptr": 1836, "obj": {"m_origin": o, "m_dirVec": d, "m_endParams": [a, b]}}


def test_pot_points_chain():
    rec = {'fields': {"m_curveLoop": {"handle": 0, "ptr": 1, "obj": {"m_open": 1, 'm_curves': [
        _line([0, 0, 0], [1, 0, 0], 0.0, 10.0), _line([10, 0, 0], [0, 1, 0], 0.0, 5.0)]}}}}
    pts = pot_points(rec)
    assert np.allclose(pts, [[0, 0, 0], [10, 0, 0], [10, 5, 0]])


def test_pot_points_empty_and_bad():
    assert pot_points({'fields': {}}) == []
    assert pot_points({'fields': {'m_curveLoop': {'obj': {'m_curves': [{'obj': {'m_origin': None}}]}}}}) == []
