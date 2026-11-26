"""Revit breaks a tag label word that is wider than the label by itself between characters ("Retu" / "rn" on 2022 rme_basic duct tags)."""
from rvtsheets.viewdraw import wrap_text


def _w(t, em=1.0):
    from rvtsheets.viewdraw import _font
    f = _font("Arial", False)
    return f.getlength(t) / 200.0 * em if f else len(t) * 0.5 * em


def test_long_word_breaks_by_characters(monkeypatch):
    monkeypatch.setenv("RVT_WRAP_BREAKWORD", "1")
    width = (_w("Retu") + _w("Retur")) / 2
    lines = wrap_text("Return", width, 1.0, "Arial", break_words=True).split("\n")
    assert "".join(lines) == "Return" and len(lines) == 2 and all(_w(l) <= width for l in lines)


def test_default_and_switch_keep_words(monkeypatch):
    width = _w("Retu")
    assert wrap_text("Return", width, 1.0, "Arial") == "Return"
    monkeypatch.setenv("RVT_WRAP_BREAKWORD", "0")
    assert wrap_text("Return", width, 1.0, "Arial", break_words=True) == "Return"


def test_fitting_words_unchanged():
    assert wrap_text("Supply Air", 100.0, 1.0, "Arial", break_words=True) == "Supply Air"
