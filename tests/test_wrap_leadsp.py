"""(c1x-opussheetwords, RVT_WRAP_LEADSP) a text note paragraph's leading space is measured: 2022 rst_basic S204 TextNote 1387496
'\\fs40  Spread footing (1177820) (F)' (stored width 0.30137 ft = 260.4 pt at 20 pt Arial) wraps '(F)' in Revit's PDF"""
from rvtsheets.viewdraw import wrap_text

W = 260.4 / 72 / 12; EM = 20 / 72 / 12


def test_leading_space_wraps():
    assert wrap_text(' Spread footing (1177820) (F)\nScale 1 : 20', W, EM, 'Arial').split('\n') == [' Spread footing (1177820)', '(F)', 'Scale 1 : 20']


def test_off_switch(monkeypatch):
    monkeypatch.setenv('RVT_WRAP_LEADSP', '0')
    assert wrap_text(' Spread footing (1177820) (F)', W, EM, 'Arial') == 'Spread footing (1177820) (F)'


def test_no_leading_space_unchanged():
    assert wrap_text('Spread footing (1177820) (F)', W, EM, 'Arial') == 'Spread footing (1177820) (F)'
