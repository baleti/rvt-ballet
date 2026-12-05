"""Linear dimension endpoints are drawn from the referenced style, in paper units."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from rvtsheets.annot import Annotations
from rvtsheets.reader import File
from rvtsheets.style import Resolver


def draw(kind=0, filled=False, closed=False, centered=False, none=False, interior=False):
    # Real record layout, with reversed witness order and unsigned parameter ids.
    def doubles(values):
        return {'m_paramSet': [{'m_paramId': k % (1 << 64), 'm_value': v} for k, v in values.items()]}

    def record(cls, **fields):
        return {'class': cls, 'fields': fields}

    refs = [[10, 2, 0], [0, 2, 0]]
    if interior:
        refs.insert(1, [4, 2, 0])
    records = {
        1: record('LinearDimString', m_styleSymbolId=2, m_refPnts=refs,
                  m_pDimLine={'m_origin': [0, 0, 0], 'm_dirVec': [1, 0, 0]}),
        2: record('DimensionStyle', m_arrowHeadStyleId=-1 if none else 3,
                  m_tickCategoryId=9, m_interiorTickMarkStyleId=4,
                  m_pParamValueSetDouble=doubles({-1006404: 1 / 192, -1006431: 1 / 192})),
        3: record('LeaderStyle', m_tickType=kind, m_arrowFilled=filled, m_arrowClosed=closed,
                  m_pParamValueSetInt={'m_paramSet': [{'m_paramId': -1006447, 'm_value': 4}]},
                  m_arrowCentered=centered, m_symbolInfo={'m_name': 'User named 1/2"'},
                  m_pParamValueSetDouble=doubles({-1006414: 1 / 128, -1006426: math.pi / 3})),
        4: record('LeaderStyle', m_tickType=3, m_arrowFilled=True,
                  m_pParamValueSetDouble=doubles({-1006414: 1 / 64})),
    }
    f = File.__new__(File)
    f.idbits = 64
    f.rec = lambda eid, *args: records.get(eid)
    f.recs = lambda *classes: []
    doc = {'views': {}, 'fonts': {}, 'text_types': {}, 'gstyles': {}, 'line_patterns': {},
           'categories': {9: {'proj': {'pen': 1, 'color': [20, 30, 40]}},
                          -2000260: {'proj': {'pen': 3}}}}
    return Annotations(SimpleNamespace(f=f, doc=doc)).dimension(
        1, np.zeros(3), np.eye(3), 8, Resolver(doc, {}, 8))


def marks(**kwargs):
    return [p for p in draw(**kwargs) if p.get('part') == 'arrow']


def test_diagonal_paper_size_pen_and_extensions():
    prims = draw()
    tip = next(p for p in prims if p.get('part') == 'arrow')
    assert np.allclose(sorted(tip['pts']), [[10 - 1/32, -1/32], [10 + 1/32, 1/32]])
    assert tip['style']['w'] == 0.1
    assert tip['style']['rgb'] == [20, 30, 40]
    witness = next(p for p in prims if p.get('part') == 'witness')
    assert np.allclose(witness['pts'][-1], [10, -8/192])
    assert np.allclose(prims[0]['pts'], [[-8/192, 0], [10 + 8/192, 0]])


@pytest.mark.parametrize('filled,closed', [(False, False), (False, True), (True, False)])
def test_arrows_point_to_both_ends(filled, closed):
    arrows = marks(kind=8, filled=filled, closed=closed)
    assert len(arrows) == 2
    for arrow, x, sign in zip(arrows, [10, 0], [-1, 1]):
        assert arrow['t'] == ('fill' if filled else 'line')
        pts = arrow['loops'][0] if filled else arrow['pts']
        assert np.allclose(pts[1], [x, 0])
        assert np.allclose(pts[0], [x + sign/16, sign * math.tan(math.pi/6)/16])
        if closed:
            assert pts[-1] == pts[0]


def test_dot_none_and_chained_style():
    assert marks(none=True) == []
    ring = marks(kind=3)[0]['pts']
    assert np.allclose(np.linalg.norm(np.asarray(ring) - [10, 0], axis=1), 1/32)
    inner = marks(interior=True)[1]
    assert inner['t'] == 'fill' and inner['color'] == [20, 30, 40]
    assert np.allclose(np.linalg.norm(np.asarray(inner['loops'][0]) - [4, 0], axis=1), 1/16)


def test_centered_heavy_end():
    heavy = marks(kind=7, centered=True)[1]
    assert np.allclose(heavy['pts'], [[-1/32, 0], [1/32, 0]])
    assert heavy['style']['pen'] == 4


@pytest.mark.parametrize('kind,corners', [(9, 3), (10, 4)])
def test_filled_and_outline_shapes(kind, corners):
    filled = marks(kind=kind, filled=True)[0]
    outline = marks(kind=kind)[0]
    assert len(filled['loops'][0]) == corners
    assert outline['pts'] == filled['loops'][0] + [filled['loops'][0][0]]


def test_filled_dot_and_target():
    circle = marks(kind=3, filled=True)[0]
    assert circle['t'] == 'fill'
    target = marks(kind=11)
    assert len(target) == 6  # a ring and two diameters at both ends
    assert np.allclose(np.mean(target[1]['pts'], axis=0), [10, 0])
