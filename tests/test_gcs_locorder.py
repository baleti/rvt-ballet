# Revit 2022 / 2023 PDFs of rst_advanced S-2.x: column location labels name -y grids first, then x grids (either sign), then +y, arcs last
from rvtsheets.gcsched import loc_key, loc_order

PX, MX, PY, MY = {'m_xVec': [1, 0, 0]}, {'m_xVec': [-1, 0, 0]}, {'m_xVec': [0, 1, 0]}, {'m_xVec': [0, -1, 0]}
ARC = {'m_xVec': [1, 0, 0], 'm_center': [0, 0, 0]}


def first(a, b):
    return a if loc_key(a[1]) <= loc_key(b[1]) else b


def test_revit_labels():
    for a, b in ((('C', PX), ('1.1', PY)), (('D.1', MX), ('1', PY)), (('.75', MY), ('B.1', MX)), (('.5', MY), ('E', PX)), (('.5', MY), ('.25', ARC))):
        assert first(a, b)[0] == a[0] and first(b, a)[0] == a[0]


def test_unknown_last():
    assert loc_key({}) == 2 and loc_key(None) == 2 and loc_key(PY) < loc_key({})


def test_name_digit_last():
    # rst_basic 2022 / 2023 S205 'A(-102)-2', 'D-6' (number grids run -y) and rst_advanced '.75-C', '.5-E', '.5-.25' (arc last), 'C-1.1'
    for a, b in ((('A', PX), ('2', MY)), (('D', MX), ('6', MY)), (('.75', MY), ('C', PX)), (('.75', MY), ('B.1', MX)), (('.5', MY), ('E', PX)),
                 (('.5', MY), ('.25', ARC)), (('C', PX), ('1.1', PY)), (('D.1', MX), ('1', PY))):
        assert loc_order(*a) < loc_order(*b), (a[0], b[0])
