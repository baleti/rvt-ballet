"""RVT_ELEV_VIEWNAME: an elevation tag type with m_showViewName 1 / m_viewNamePos 1 prints the arrow's view name beyond the detail number."""
import numpy as np
from rvtsheets.annot import view_name_label

AF = {'m_showViewName': 1, 'm_viewNamePos': 1}


def test_upright_beyond_number(monkeypatch):
    monkeypatch.delenv('RVT_ELEV_VIEWNAME', raising=False)
    t, o, x = view_name_label(AF, [10.0, 20.0, 0.0], np.array([0.0, 1.0]), 2.0, 'South')       # arrow up: horizontal name above
    assert t == 'South' and np.allclose(o, [10.0, 20.0 + 4.98]) and np.allclose(x, [1.0, 0.0])
    assert np.allclose(view_name_label(AF, [0, 0, 0], np.array([-1.0, 0.0]), 1.0, 'East')[2], [0.0, 1.0])     # vertical names read upward
    assert np.allclose(view_name_label(AF, [0, 0, 0], np.array([1.0, 0.0]), 1.0, 'West')[2], [0.0, 1.0])


def test_not_shown(monkeypatch):
    assert view_name_label(dict(AF, m_showViewName=0), [0, 0, 0], np.array([0.0, 1.0]), 1.0, 'South') is None
    monkeypatch.setenv('RVT_ELEV_VIEWNAME', '0')
    assert view_name_label(AF, [0, 0, 0], np.array([0.0, 1.0]), 1.0, 'South') is None
