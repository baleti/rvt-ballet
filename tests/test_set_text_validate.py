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


_PLAIN = rb'{\rtf1\ansi{\fonttbl{\f0 Arial;}}\fs24 Page 1\par}'

def test_same_value_refused_no_change():
    # item 89: a no-op set_text (value equal to the current run) is refused cleanly instead of rewriting the stream
    with pytest.raises(ValueError, match='already'): edit._rtf_set_text(_PLAIN, 'Page 1')

def test_other_value_replaces_only_the_run():
    out = edit._rtf_set_text(_PLAIN, 'Page 2')
    assert out == rb'{\rtf1\ansi{\fonttbl{\f0 Arial;}}\fs24 Page 2\par}'

def test_leading_space_value_roundtrips():
    assert edit._rtf_set_text(_PLAIN, ' Page 1 ').endswith(rb'\fs24  Page 1 \par}')


@pytest.mark.parametrize('order', ['text_first', 'delete_first'])
def test_set_text_and_delete_same_note_compose_to_delete(monkeypatch, order):
    # item 88: a text edit and a delete of the same element must never leave a half-applied pair: both orders collapse to the delete alone
    monkeypatch.setenv('RVTBALLET_ENABLE_TEXTCONTENT', '1'); monkeypatch.setenv('RVTBALLET_ENABLE_DELETE', '1')
    t = edit.validate_op({'op': 'set_text', 'eid': 5, 'value': 'A'}); d = edit.validate_op({'op': 'delete', 'eid': 5})
    assert edit.compose([t, d] if order == 'text_first' else [d, t]) == [{'op': 'delete', 'eid': 5}]


def test_length_cap_4096(monkeypatch):
    # item 98: no unbounded value; 4096 passes (verified range reaches 4004), 4097 is refused cleanly
    monkeypatch.setenv('RVTBALLET_ENABLE_TEXTCONTENT', '1')
    assert _ok('a' * 4096)['value'] == 'a' * 4096
    with pytest.raises(edit.EditError, match='4096'): _ok('a' * 4097)


class _Tr:
    def __init__(self, cls='Group'): self.cls = cls
    def trace(self, eid): return (0, 0, {'class': self.cls}, [])
class _Ed:
    def __init__(self, cls='Group'):
        class G: pass
        self.g = G(); self.g.e = _Tr(cls); self.src = 'x.rvt'

def _stub_field(values):
    def f(ed, eid, name):
        if name not in values: raise KeyError(name)
        return values[name]
    return f

def test_group_member_note_refused(monkeypatch):
    # item 97: a note that is a group member must not be edited alone (the move rule): refused at the edit stage with a text-specific reason
    monkeypatch.setattr(edit, '_field64', _stub_field({'Element.m_designOptionId': 2 ** 64 - 1, 'GroupMembership.m_groupId': 840774}))
    monkeypatch.delenv('RVTBALLET_MOVE_ANY', raising=False)
    with pytest.raises(edit.EditError, match='editing the text of one member alone'): edit._set_text(_Ed(), {'eid': 5, 'value': 'x'})

def test_design_option_note_refused(monkeypatch):
    monkeypatch.setattr(edit, '_field64', _stub_field({'Element.m_designOptionId': 4242}))
    monkeypatch.delenv('RVTBALLET_MOVE_ANY', raising=False)
    with pytest.raises(edit.EditError, match='editing a design-option element'): edit._set_text(_Ed(), {'eid': 5, 'value': 'x'})

def test_ungrouped_note_passes_the_group_guard(monkeypatch):
    # not in a group: the guard lets it through (the next check, 'one RTF stream', then refuses the empty stub log)
    monkeypatch.setattr(edit, '_field64', _stub_field({'Element.m_designOptionId': 2 ** 64 - 1, 'GroupMembership.m_groupId': 2 ** 64 - 1}))
    monkeypatch.delenv('RVTBALLET_MOVE_ANY', raising=False)
    with pytest.raises(edit.EditError, match='one RTF stream'): edit._set_text(_Ed(), {'eid': 5, 'value': 'x'})
