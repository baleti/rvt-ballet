"""Synthetic test: walls whose type is a curtain-wall type draw no body of their own (Revit shows only their panels and mullions,
which are separate elements). Before the fix every curtain wall got a heavy cut outline."""
import pytest
from rvtsheets import viewdraw as VD


class _F:
    def __init__(self, by): self.by = by
    def recs(self, c): return self.by.get(c, [])
    def eid(self, v): return v


def _drawer(by, prims):
    d = VD.ViewDrawer.__new__(VD.ViewDrawer)
    d.f = _F(by); d.doc = {'views': {}}; d._piece = None
    d._draw = lambda vid, *a, **k: {'prims': [dict(p) for p in prims], 'stats': {}}
    return d


BY = {'NewCurtainWallType': [{'id': 10, 'fields': {}}], 'BasicWallType': [{'id': 11, 'fields': {}}],
      'SWall': [{'id': 1, 'fields': {'m_WallAttributesId': 10}}, {'id': 2, 'fields': {'m_WallAttributesId': 11}}],
      'ArcWall': [{'id': 3, 'fields': {'m_WallAttributesId': 10}}]}
PRIMS = [{'t': 'cut', 'elem': 1}, {'t': 'cut', 'elem': 2}, {'t': 'line', 'elem': 3}, {'t': 'line', 'elem': 4}]


def test_curtain_walls_found_by_type_class():
    assert _drawer(BY, PRIMS)._curtain_walls() == {1, 3}


def test_curtain_wall_body_not_drawn():
    out = _drawer(BY, PRIMS).draw(99)['prims']
    assert [p['elem'] for p in out] == [2, 4]


def test_switch_off(monkeypatch):
    monkeypatch.setenv('RVT_CURTAIN_BODY', '0')
    assert [p['elem'] for p in _drawer(BY, PRIMS).draw(99)['prims']] == [1, 2, 3, 4]


def test_no_curtain_types_nothing_dropped():
    by = {k: v for k, v in BY.items() if k != 'NewCurtainWallType'}
    assert len(_drawer(by, PRIMS).draw(99)['prims']) == 4
