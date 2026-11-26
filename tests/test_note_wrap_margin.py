from rvtsheets.viewdraw import note_wrap_width, wrap_text

EM = 0.016404199475065617 / 0.72           # 2022 rme M601 note type: 3/16" Arial, em in paper feet
TXT = 'Turning Vanes at Elbows with Flow Greater Than 475 L/s; Typical'


def test_note_wraps_inside_border_offsets():
    # Revit 2022 PDF M601: 'Turning Vanes at' / 'Elbows with Flow' / 'Greater Than 475 L/s;' / 'Typical' in a 0.25866 ft note
    w = note_wrap_width(0.25866104642301213)
    assert wrap_text(TXT, w, EM, 'Arial').split('\n') == ['Turning Vanes at', 'Elbows with Flow', 'Greater Than 475 L/s;', 'Typical']


def test_switch_off_and_labels_keep_full_width(monkeypatch):
    assert note_wrap_width(0.25, 'TagNote') == 0.25
    monkeypatch.setenv('RVT_NOTE_WRAP_MARGIN', '0')
    assert note_wrap_width(0.25) == 0.25
