"""MEP discipline plans / sections draw architectural and structural model categories halftone (Revit 2023 PDF rme_basic E201, Electrical
lighting plan without overrides: walls, doors, curtain walls, columns 170 grey; fixtures, wires, plumbing fixtures black)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def test_electrical_plan_greys_walls_not_fixtures(monkeypatch):
    monkeypatch.setenv('RVT_MEP_HALFTONE', '1')
    cats = {-2000171: {'parent': -2000170}, 77: {'parent': -2000011}}
    el = {'discipline': 8, 'kind': 'plan'}
    assert viewdraw.discipline_halftone(el, -2000011, cats)                         # walls
    assert viewdraw.discipline_halftone(el, -2001330, cats)                         # structural columns
    assert viewdraw.discipline_halftone(el, 77, cats)                               # subcategory of walls
    assert not viewdraw.discipline_halftone(el, -2001120, cats)                     # lighting fixtures
    assert not viewdraw.discipline_halftone(el, -2001160, cats)                     # plumbing fixtures
    assert viewdraw.discipline_halftone({'discipline': 4, 'kind': 'section'}, -2000032, cats)
    assert not viewdraw.discipline_halftone({'discipline': 1, 'kind': 'plan'}, -2000011, cats)    # architectural
    assert not viewdraw.discipline_halftone({'discipline': 8, 'kind': '3d'}, -2000011, cats)
    monkeypatch.setenv('RVT_MEP_HALFTONE', '0'); assert not viewdraw.discipline_halftone(el, -2000011, cats)
