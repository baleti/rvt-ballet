"""RVT_WRAP_MULTISP: a run of spaces between words is measured as one space when wrapping (both are printed)."""
from rvtsheets.viewdraw import wrap_text

EM = 0.08796296296296298


def test_double_space_measured_once(monkeypatch):
    # 2022 / 2023 rst_advanced S-3.0 TextNote 165738 (drafting view 1:4): Revit prints '150mm  MAX.' / '(TYP)'
    monkeypatch.delenv('RVT_WRAP_MULTISP', raising=False)
    assert wrap_text('150mm  MAX. (TYP)', 0.537037037037037, EM, 'Arial').split('\n') == ['150mm  MAX.', '(TYP)']
    monkeypatch.setenv('RVT_WRAP_MULTISP', '0')
    assert wrap_text('150mm  MAX. (TYP)', 0.537037037037037, EM, 'Arial').split('\n')[0].strip() == '150mm'
