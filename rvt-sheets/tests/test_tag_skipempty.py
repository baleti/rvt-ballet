"""RVT_TAG_SKIPEMPTY: a tag label parameter with no value is left out with its separator (2024 Snowdon Structural S600 detail tags:
'Type Comments' (empty) + ' ' + 'Comments' print 'Stirrups per Schedule' at the label origin in Revit's PDF; ours had a leading space)."""
from rvtsheets.annot import join_label


def test_empty_first_param_no_leading_space(monkeypatch):
    monkeypatch.delenv('RVT_TAG_SKIPEMPTY', raising=False)
    assert join_label(['', 'Stirrups per Schedule'], [' ', ' '], [True, False]) == 'Stirrups per Schedule'


def test_empty_middle_param_single_separator(monkeypatch):
    monkeypatch.delenv('RVT_TAG_SKIPEMPTY', raising=False)
    assert join_label(['A', '', 'B'], [' ', '\n', ' '], [False, True, False]) == 'A B'


def test_values_kept_and_old_behaviour(monkeypatch):
    monkeypatch.delenv('RVT_TAG_SKIPEMPTY', raising=False)
    assert join_label(['CW', '12"'], [' ', ''], [False, False]) == 'CW12"'
    monkeypatch.setenv('RVT_TAG_SKIPEMPTY', '0')
    assert join_label(['', 'Stirrups per Schedule'], [' ', ' '], [True, False]) == ' Stirrups per Schedule'
