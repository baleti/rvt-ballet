"""Girder subcategory (-2001322) geometry is not drawn in 3D views: Snowdon Structural CoverSheet 3D prints thin beams in the Revit PDF,
our extra Girder solids printed every girder at pen 6 (P .802 -> .863 hidden, R unchanged). Plans keep it."""
from types import SimpleNamespace
from rvtsheets.viewdraw import ViewDrawer


class Fake:
    def __init__(self):
        self.doc = {"gstyles": {21774: {"cat": -2001322}, 150: {"cat": -2001320}}}
        self.vis = SimpleNamespace(effective=lambda ev: ev, hidden_categories=lambda ev: (set(), None))


def hidden(kind, gs):
    return ViewDrawer._gs_hidden(Fake(), {"kind": kind}, gs)


def test_girder_hidden_in_3d_only():
    assert hidden("3d", 21774) is True
    assert hidden("plan", 21774) is False
    assert hidden("3d", 150) is False


def test_switch(monkeypatch):
    monkeypatch.setenv("RVT_GIRDER_3D_HIDE", "0")
    assert hidden("3d", 21774) is False
