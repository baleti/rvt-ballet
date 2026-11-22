import pytest
from rvtballet import edit


@pytest.mark.parametrize('v', [float('nan'), float('inf'), -float('inf'), 1e7, 1e-13, True, '1'])
def test_hostile_type_num_values_refused(monkeypatch, v):
    monkeypatch.setenv('RVTBALLET_ENABLE_TYPEPARAM', '1')
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    with pytest.raises(edit.EditError):
        edit.validate_op({'op': 'set_type_num', 'eid': 5, 'param': 'Width', 'value': v})


def test_ordinary_type_num_accepted(monkeypatch):
    monkeypatch.setenv('RVTBALLET_ENABLE_TYPEPARAM', '1')
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    assert edit.validate_op({'op': 'set_type_num', 'eid': 5, 'param': 'Width', 'value': 2.5})['value'] == 2.5
