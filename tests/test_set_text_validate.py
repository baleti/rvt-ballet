import os
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
import pytest
from rvtballet import edit

def _ok(v='Hello'): return edit.validate_op({'op': 'set_text', 'eid': 5, 'value': v})

def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv('RVTBALLET_ENABLE_TEXTCONTENT', raising=False)
    with pytest.raises(edit.EditError, match='disabled'): _ok()

@pytest.mark.parametrize('v', ['', '   ', 'a\nb', 'a\x00b', '中文', 5, None, ['x']])
def test_bad_text_refused(monkeypatch, v):
    monkeypatch.setenv('RVTBALLET_ENABLE_TEXTCONTENT', '1')
    with pytest.raises(edit.EditError): edit.validate_op({'op': 'set_text', 'eid': 5, 'value': v})

def test_good_text_and_compose_last_wins(monkeypatch):
    monkeypatch.setenv('RVTBALLET_ENABLE_TEXTCONTENT', '1')
    assert _ok('café')['value'] == 'café'
    assert edit.compose([_ok('A'), _ok('B')]) == [{'op': 'set_text', 'eid': 5, 'value': 'B'}]

def test_unknown_key_refused(monkeypatch):
    monkeypatch.setenv('RVTBALLET_ENABLE_TEXTCONTENT', '1')
    with pytest.raises(edit.EditError): edit.validate_op({'op': 'set_text', 'eid': 5, 'value': 'x', 'match': 'y'})
