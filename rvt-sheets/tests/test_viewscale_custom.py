"""RVT_VIEWSCALE_CUSTOM: a non-standard metric view scale prints without Revit's leading space, so no VIEWSCALE_DX."""
from rvtsheets.sheet import SheetComposer


class C(SheetComposer):
    def __init__(self, imp): self._imp = imp


def test_custom_metric_scale_not_spaced(monkeypatch):
    monkeypatch.delenv('RVT_VIEWSCALE_CUSTOM', raising=False)
    assert C(False).viewscale_spaced({'View Scale': '1 : 50'}) and C(False).viewscale_spaced({'View Scale': '1 : 100'})
    assert not C(False).viewscale_spaced({'View Scale': '1 : 96'})
    assert C(True).viewscale_spaced({'View Scale': '1 : 96'}) and C(False).viewscale_spaced({'View Scale': ''})
    monkeypatch.setenv('RVT_VIEWSCALE_CUSTOM', '0')
    assert C(False).viewscale_spaced({'View Scale': '1 : 96'})
