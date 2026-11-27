"""beam stick symbols in plans stop at the face of the member each end is JOINED to (m_refs m_endStructId), plus the Structural Settings
symbolic cutback; a free end (-1) is never trimmed, even when it lies inside a column / wall bbox. Revit 2024 PDF Snowdon Structural S106 (1:96):
girder lines end 12.1 pt from the column centre (half column depth + 3/32in); 6 free girder ends inside bearing walls run to their end point."""
import os, sys, types, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw

COL, COL2, WALL, BEAM, SET = -2001330, -2001330, -2000011, -2001320, None
BB = {10: (np.array([-0.5, -0.5, 0.0]), np.array([0.5, 0.5, 12.0])),       # column at the beam start
      11: (np.array([19.5, -0.5, 0.0]), np.array([20.5, 0.5, 12.0])),      # column at the beam end
      12: (np.array([19.6, -0.5, 0.0]), np.array([20.4, 5.0, 12.0])),      # bearing wall around the beam end (0.8 ft thick, along y)
      1: (np.array([0.0, -0.1, 9.0]), np.array([20.0, 0.1, 10.0]))}        # the beam
INFO = {10: {'cat': COL}, 11: {'cat': COL}, 12: {'cat': WALL}, 1: {'cat': BEAM, 'cls': 'FamilyInstance'}, 99: {'cls': 'StructSettingsElem', 'cat': None}}


def _ref(i, k): return {'handle': 4294967295, 'ptr': 1, 'obj': {'m_endStructId': i, 'm_endIdx': k}}


class _F:
    def __init__(self, refs): self.refs = refs
    def rec(self, eid, cls=None):
        if eid == 99: return {'fields': {'m_symbolicCutback': 3 / 32 / 12}}
        if eid == 1: return {'fields': {} if self.refs is None else {'m_refs': self.refs}}
        return None


def _drawer(refs):
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.stats = collections.Counter()
    d.dec = types.SimpleNamespace(f=_F(refs))
    d.vis = types.SimpleNamespace(info=types.SimpleNamespace(info=INFO, bbox=lambda e: BB.get(e)))
    return d


def _trim(refs, elems=(10, 11, 1)):
    c = [{'t': 'line', 'pts': [[0.0, 0.0, 9.5], [20.0, 0.0, 9.5]]}]
    out = _drawer(refs)._stick_trim(1, c, {'scale': 96, 'kind': 'plan'}, list(elems))
    return out[0]['pts'][0][0], out[0]['pts'][1][0]


CB = 3 / 32 / 12 * 96      # 0.75 ft model


def test_free_start_not_trimmed():
    a, b = _trim([_ref(2 ** 64 - 1, 0), _ref(11, 1)])
    assert abs(a - 0.0) < 1e-9                       # free start: runs to its end point although column 10 holds it
    assert abs(b - (19.5 - CB)) < 1e-9               # joined end: column face, then the symbolic cutback


def test_both_joined():
    a, b = _trim([_ref(10, 0), _ref(11, 1)])
    assert abs(a - (0.5 + CB)) < 1e-9 and abs(b - (19.5 - CB)) < 1e-9


def test_joined_wall_trims():
    a, b = _trim([_ref(2 ** 64 - 1, 0), _ref(12, 1)], elems=(12, 1))
    assert abs(a) < 1e-9 and abs(b - (19.6 - CB)) < 1e-9


def test_no_refs_falls_back_to_bbox_search():
    a, b = _trim(None)
    assert abs(a - (0.5 + CB)) < 1e-9 and abs(b - (19.5 - CB)) < 1e-9


def test_refs_parse():
    d = _drawer([_ref(2 ** 64 - 1, 0), _ref(11, 1)])
    assert d._stick_refs(1) == [11]
    assert _drawer(None)._stick_refs(1) is None
