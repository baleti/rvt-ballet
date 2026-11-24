"""Synthetic test: a family nested in a title block (an 'instance' prim from gfx.Collector) is expanded into its own graphics,
placed by the nested instance's transform (scale included). Before the fix the nested family drew nothing on the sheet."""
import numpy as np
import pytest
from rvtsheets import sheet as S, gfx


class _F:
    def __init__(self, graphics): self._g = graphics
    def graphics(self, sid): return self._g.get(sid)


def _composer(graphics, nested_prims):
    c = S.SheetComposer.__new__(S.SheetComposer)
    c.f = _F(graphics)
    return c


@pytest.fixture
def nested(monkeypatch):
    # symbol 2 (inner) holds one horizontal line from (0,0) to (1,0) and a text; symbol 3 nests symbol 2 again (two levels)
    prims = {2: [{'t': 'line', 'pts': [[0, 0, 0], [1, 0, 0]], 'gs': 7},
                 {'t': 'text', 'text': 'A', 'origin': [0, 0, 0], 'x': [1, 0, 0], 'y': [0, 1, 0], 'size': 0.01}],
             3: [{'t': 'instance', 'symbol': 2, 'R': [[2, 0, 0], [0, 2, 0], [0, 0, 2]], 'o': [1, 0, 0]}]}

    class _Col:
        def __init__(self, f): pass
        def collect(self, g): return [dict(p) for p in prims[g['id']]]
    monkeypatch.setattr(gfx, 'Collector', _Col)
    return _composer({2: {'id': 2, 'class': 'GElement'}, 3: {'id': 3, 'class': 'GElement'}}, prims)


def test_nested_instance_expanded_with_scale(nested):
    R = [[0, -0.5, 0], [0.5, 0, 0], [0, 0, 0.5]]           # rotated 90 deg and scaled 0.5
    out = nested._expand_nested([{'t': 'line', 'pts': [[0, 0, 0], [0, 1, 0]]}, {'t': 'instance', 'symbol': 2, 'R': R, 'o': [10, 20, 0]}])
    assert [p['t'] for p in out] == ['line', 'line', 'text']
    np.testing.assert_allclose(out[1]['pts'], [[10, 20, 0], [10, 20.5, 0]])
    assert out[2]['size'] == pytest.approx(0.005)
    np.testing.assert_allclose(out[2]['x'], [0, 1, 0], atol=1e-12)       # direction stays a unit vector
    np.testing.assert_allclose(out[2]['origin'], [10, 20, 0])


def test_two_levels_compose(nested):
    out = nested._expand_nested([{'t': 'instance', 'symbol': 3, 'R': [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 'o': [0, 5, 0]}])
    np.testing.assert_allclose(out[0]['pts'], [[1, 5, 0], [3, 5, 0]])
    assert out[1]['size'] == pytest.approx(0.02)


def test_switch_off_restores_old_behaviour(nested, monkeypatch):
    monkeypatch.setenv('RVT_TB_NESTED', '0')
    out = nested._expand_nested([{'t': 'instance', 'symbol': 2, 'R': None, 'o': None}, {'t': 'line', 'pts': [[0, 0, 0]]}])
    assert [p['t'] for p in out] == ['line']
