"""level / grid head symbols: filled regions stored without a graphics style are drawn (Snowdon 2024 'Level Head - Circle': the two
black quadrants; Revit 2024 PDF Plumbing P303 prints them; colour 0x1000000 = unset -> black)"""
import os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import datums, gfx

Q = [[0, 0, 0], [-1, 0, 0], [-1, 1, 0], [0, 1, 0]]


def _run(monkeypatch, coll):
    monkeypatch.setattr(gfx, 'Collector', lambda f: types.SimpleNamespace(collect=lambda g: coll))
    d = datums.Datums.__new__(datums.Datums)
    d.f = types.SimpleNamespace(graphics=lambda s: {'class': 'GElement'})
    d.d = types.SimpleNamespace(drawable_gs=lambda g: True, dec=types.SimpleNamespace(titleblock_symbol=lambda s: None))
    res = types.SimpleNamespace(line=lambda *a, **k: {'w': 0.1, 'rgb': [0, 0, 0]})
    return d.head(5, np.eye(3), np.zeros(3), {}, 9, res, 1.0, level=True)


def test_styleless_fill_drawn(monkeypatch):
    out = _run(monkeypatch, [{'t': 'fill', 'loops': [Q], 'gs': None, 'color': 16777216}])
    F = [p for p in out if p['t'] == 'fill']
    assert len(F) == 1 and F[0]['color'] == [0, 0, 0]
    os.environ['RVT_HEAD_FILL_NOGS'] = '0'
    try: assert not [p for p in _run(monkeypatch, [{'t': 'fill', 'loops': [Q], 'gs': None, 'color': 16777216}]) if p['t'] == 'fill']
    finally: os.environ.pop('RVT_HEAD_FILL_NOGS')


def test_styleless_lines_still_skipped(monkeypatch):
    out = _run(monkeypatch, [{'t': 'line', 'pts': Q[:2], 'gs': None}, {'t': 'fill', 'loops': [Q], 'gs': None, 'color': 16777216}])
    assert [p['t'] for p in out] == ['fill']
