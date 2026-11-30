"""RVT_SPAN_ALONG: an orientation-0 span direction symbol turns to its floor's span direction edge, read upright."""
import math
import numpy as np
from rvtsheets.annot import span_edge_angle, upright_angle


class _F:
    def __init__(self, recs): self.recs = recs
    def rec(self, i, *a): return self.recs.get(i)
    def eid(self, v): return v


def _floor(dv):
    return _F({1: {'class': 'Floor', 'fields': {'m_cellList': {'m_cells': [{'m_groupId': 7}, {'m_directionId': 2}]}}},
               2: {'class': 'CurveElem', 'fields': {'m_pCurveDriver': {'m_pCrv': {'m_dirVec': dv, 'm_origin': [0, 0, 0]}}}}})


def test_edge_along_y_reads_bottom_to_top():
    # Snowdon Structural 2024 S107 deck 727212: edge along model y, Revit's text runs up the sheet
    assert abs(span_edge_angle(_floor([0.0, 1.0, 0.0]), 1, np.eye(3)) - math.pi / 2) < 1e-9
    assert abs(span_edge_angle(_floor([0.0, -1.0, 0.0]), 1, np.eye(3)) - math.pi / 2) < 1e-9


def test_edge_upright_and_none():
    a = span_edge_angle(_floor([-math.cos(0.4), -math.sin(0.4), 0.0]), 1, np.eye(3))
    assert abs(a - 0.4) < 1e-9
    assert span_edge_angle(_F({1: {'class': 'Floor', 'fields': {}}}), 1, np.eye(3)) is None
    assert upright_angle([1.0, 0.0]) == 0.0 and upright_angle([-1.0, 1e-9]) == 0.0
