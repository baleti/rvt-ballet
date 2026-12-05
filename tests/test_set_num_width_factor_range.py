"""c3x-opusjudge 237: Width Factor outside Revit's range was accepted and saved (Structural 2026 sample, TextNoteType 388: 0 / 0.001 / 1000 / 1e5 open clean,
but Revit's own Parameter.Set refuses them). Revit 2026 VM strict twin: accepts 0.1, 0.5, 1.5, 3, 10; refuses 0.0999, 10.01 and beyond. Fails without DOUBLE_RANGE."""
import pytest
from rvtballet import edit
def op(v): return {'op': 'set_num', 'eid': 388, 'param': 'Width Factor', 'kind': 'Double', 'value': v}
@pytest.mark.parametrize('v', [0.0, 0.001, 0.0999, 10.01, 50.0, 1000.0, 1e5, -1.0])
def test_out_of_range_refused(v, monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    with pytest.raises(edit.EditError, match='outside the range Revit accepts|negative value|zero value for'): edit.validate_op(op(v))
@pytest.mark.parametrize('v', [0.1, 0.5, 1.5, 3.0, 10.0])
def test_in_range_not_refused_by_range(v, monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    try: edit.validate_op(op(v))
    except edit.EditError as x: assert 'outside the range' not in str(x)
