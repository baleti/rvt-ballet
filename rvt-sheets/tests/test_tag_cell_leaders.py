"""2022+ multi-reference tags (m_cellList m_references): one leader per reference, ending on the tagged element's drawn extent, with the tag
type's LeaderStyle arrowhead painted in the tag's draw order (Revit 2026 PDF, Snowdon Structural S600 'Drilled Pier': 5 labels, 7 arrows,
ends within 0.03 pt). Master drew no leader for these tags, and arrowheads created after the draw order sank under masking regions."""
import os
import numpy as np
import pytest
from rvtsheets.viewdraw import ViewDrawer

ST = {'tick': 8, 'filled': True, 'closed': False, 'ang': 0.2617993877991492, 'size': 1 / 96.0}


def bar(eid, x0, x1, y0, y1, order=1):
    return {'t': 'line', 'pts': [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], 'elem': eid, 'layer': 'symbolic', 'order': order}


def leader(pts, tagged, order=26):
    return {'t': 'line', 'pts': pts, 'elem': 99, 'layer': 'annotation', 'part': 'leader', 'order': order, 'style': {'w': 0.1}, '_tagbox': (tagged, [0.0, 0.0], ST, 8.0)}


def test_straight_and_elbowed_ends_and_arrows():
    prims = [bar(1, -5.125, -3.875, 3.708, 3.75), bar(2, -5.125, -3.875, 3.417, 3.458),
             {'t': 'fill', 'loops': [[[-6, 0], [0, 0], [0, 6], [-6, 0]]], 'elem': 3, 'layer': 'mask', 'order': 1}]
    tb = [leader([[-2.355, 3.729], [-4.5, 3.729]], 1), leader([[-2.355, 3.729], [-3.081, 3.729], [-4.5, 3.44]], 2)]
    arrows = ViewDrawer._tagbox_ends(prims + tb, tb)
    assert np.allclose(tb[0]['pts'][-1], [-3.875, 3.729])                  # straight: near edge, level with the head
    assert np.allclose(tb[1]['pts'][-1], [-3.875, 3.4375])                 # elbowed: near edge, box centre height
    fills = [a for a in arrows if a['t'] == 'fill']
    assert len(fills) == 2 and all(a['order'] == 26 for a in arrows)      # painted with the tag, above the mask (order 1)
    L = np.asarray(fills[0]['loops'][0]); assert np.isclose(np.linalg.norm(L[1] - L[0]), 8.0 / 96 / np.cos(ST['ang'] / 2), atol=1e-9)


CORPUS = os.path.expanduser('~/rvt-research/corpus')
FILES = {2024: CORPUS + '/2024/43_Snowdon_Towers_Sample_Structural.rvt', 2026: CORPUS + '/2026/55_Snowdon_Towers_Sample_Structural.rvt'}


@pytest.mark.parametrize('year', sorted(FILES))
def test_snowdon_s600_fan_of_three(year):
    """2026 stores the references in m_cellList m_references, 2024 in m_taggedEntitiesCell m_taggedEntities (m_taggedId): same leaders"""
    F = FILES[year]
    if not os.path.exists(F): pytest.skip('Autodesk sample not on this machine')
    from rvtsheets.decode import Decoder
    dec = Decoder(F); doc = dec.doc(); dr = ViewDrawer(dec, doc).draw(900694)
    ld = [p for p in dr['prims'] if p.get('elem') == 908206 and p.get('part') == 'leader']
    ar = [p for p in dr['prims'] if p.get('elem') == 908206 and p.get('part') == 'arrow' and p['t'] == 'fill']
    assert len(ld) == 3 and len(ar) == 3
    ends = sorted(tuple(np.round(p['pts'][-1], 3)) for p in ld)
    assert np.allclose(ends, [(-3.875, 3.146), (-3.875, 3.438), (-3.875, 3.729)], atol=0.002)     # Revit PDF, model feet
    mask = max(p.get('order', -2) for p in dr['prims'] if p.get('elem') == 901469)
    assert all(p.get('order', -2) > mask for p in ar)
