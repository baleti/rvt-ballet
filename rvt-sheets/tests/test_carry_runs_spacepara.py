"""Rich-text runs survive an empty paragraph that holds a single space (Snowdon cover note 'How to use this project':
the wrap drops the space, the runs gave up and the italic model names printed regular)."""
from rvtsheets.viewdraw import _carry_runs

PLAIN = "folder.\n \nThe models"
STYLED = [[("folder.", False, False)], [(" ", False, False)], [("The models", False, True)]]


def test_space_paragraph_keeps_runs():
    r = _carry_runs(PLAIN, STYLED, "folder.\n\nThe models")
    assert r is not None
    assert r[-1] == [("The models", False, True)]


def test_switch_off(monkeypatch):
    monkeypatch.setenv("RVT_RUNS_SPACEPARA", "0")
    assert _carry_runs(PLAIN, STYLED, "folder.\n\nThe models") is None
