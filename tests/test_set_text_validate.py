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

R = rb'{\rtf1\ansi{\fonttbl\f0\fnil Arial;}\pard\pardirnatural\f0\fs24 Hello\par}'

def test_pard_is_not_a_paragraph():
    assert edit._rtf_set_text(R, 'café {x}') == rb'{\rtf1\ansi{\fonttbl\f0\fnil Arial;}\pard\pardirnatural\f0\fs24 caf\'e9 \{x\}\par}'

def test_two_paragraphs_and_two_runs_refused():
    with pytest.raises(ValueError): edit._rtf_set_text(R.replace(b'\\par}', b'\\par B\\par}'), 'x')
    with pytest.raises(ValueError): edit._rtf_set_text(R.replace(b'Hello', b'Hello\\b\\fs30 bold'), 'x')

def test_same_text_refused():
    with pytest.raises(ValueError): edit._rtf_set_text(R, 'Hello')
