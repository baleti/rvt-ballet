from rvtsheets.viewdraw import note_wrap_width, wrap_text

PT = 1 / 72 / 12                                  # paper feet per point


def _wrap(t, w_ft, em_pt, break_words=False):
    em = em_pt * PT
    return wrap_text(t, note_wrap_width(w_ft, 'TextNote', em), em, 'Arial', break_words=break_words, char_width=w_ft).split('\n')


def test_wide_note_20pt_wraps_as_revit():
    # 2022 rme M601 (Revit PDF): 'Turning Vanes at Elbows' does not fit the 223.5 pt note at a 20 pt em
    assert _wrap('Turning Vanes at Elbows with Flow Greater Than 475 L/s; Typical', 0.25866104642301213, 20) == \
        ['Turning Vanes at', 'Elbows with Flow', 'Greater Than 475 L/s;', 'Typical']


def test_small_type_note_keeps_last_word_on_line():
    # 2024 Snowdon HVAC M106 (Revit PDF): 'Note: Water Heater vent duct shown' fits the 154.8 pt note at a 9.5 pt em (k 0.979 wrapped 'shown')
    t = 'Note: Water Heater vent duct shown but is part of the plumbing scope of work. The plumbing model elements are visible to aid coordination.'
    want = ['Note: Water Heater vent duct shown', 'but is part of the plumbing scope of', 'work. The plumbing model elements', 'are visible to aid coordination.']
    assert _wrap(t, 0.1791368672428142, 9.5) == want
    assert wrap_text(t, note_wrap_width(0.1791368672428142), 9.5 * PT, 'Arial').split('\n') != want      # the old proportional k rule fails here


def test_over_wide_word_breaks_against_full_width():
    # 2022 rme M601 duct note 'Return Air Flow' in a 43.4 pt note at 20 pt: Revit prints 'Retu' / 'rn' / 'Air' / 'Flow'
    assert _wrap('Return Air Flow', 0.05021844521999394, 20, break_words='note') == ['Retu', 'rn', 'Air', 'Flow']


def test_switch_back_to_k(monkeypatch):
    monkeypatch.setenv('RVT_NOTE_WRAP_EM', 'k')
    assert abs(note_wrap_width(0.25, 'TextNote', 0.02) - 0.25 * 0.979) < 1e-12
