from rvtsheets.viewdraw import note_wrap_width, note_breaks_words, wrap_text

EM = 40 / 2 / 72 / 12                     # 2022 rme M601 notes: RTF \fs40 = 20 pt em (printed 20.0 pt in Revit's PDF), paper feet


def test_note_wraps_inside_scaled_width():
    # Revit 2022 PDF M601: 'Turning Vanes at' / 'Elbows with Flow' / 'Greater Than 475 L/s;' / 'Typical' in a 0.25866 ft note
    w = note_wrap_width(0.25866104642301213)
    assert wrap_text('Turning Vanes at Elbows with Flow Greater Than 475 L/s; Typical', w, EM, 'Arial').split('\n') == \
        ['Turning Vanes at', 'Elbows with Flow', 'Greater Than 475 L/s;', 'Typical']


def test_narrow_note_breaks_word_between_characters():
    # M601 duct note 'Return Air Flow' in a 0.0502 ft note: Revit prints 'Retu' / 'rn' / 'Air' / 'Flow'
    w = note_wrap_width(0.05021844521999394)
    assert wrap_text('Return Air Flow', w, EM, 'Arial', break_words='note' if note_breaks_words() else False).split('\n') == ['Retu', 'rn', 'Air', 'Flow']


def test_switch_off_and_labels_keep_full_width(monkeypatch):
    assert note_wrap_width(0.25, 'TagNote') == 0.25 and not note_breaks_words('TagNote')
    monkeypatch.setenv('RVT_NOTE_WRAP_MARGIN', '0')
    assert note_wrap_width(0.25) == 0.25
