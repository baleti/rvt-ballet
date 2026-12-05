from rvtsheets.schedule import cell_text_size

FONT = {'name': 'Arial', 'size': 1 / 8 / 12}


def _st(flag):
    return {'m_textSize': 12.0, 'm_oHelper': {'handle': 4294967295, 'ptr': 1, 'obj': {'m_fontSize': flag}}}


def test_size_not_overridden_uses_schedule_font():
    # 2022 rst_basic S001 note rows: m_textSize 12.0 with m_oHelper.m_fontSize 0 -> Revit prints the schedule font (1/8 in)
    assert abs(cell_text_size(_st(0), FONT) - 1 / 8 / 12) < 1e-12


def test_overridden_size_and_switch(monkeypatch):
    assert abs(cell_text_size(_st(1), FONT) - 0.12 / 12) < 1e-12
    monkeypatch.setenv('RVT_CELL_FONTSIZE_FLAG', '0')
    assert abs(cell_text_size(_st(0), FONT) - 0.12 / 12) < 1e-12


def test_title_cell_uses_same_flag():
    # S001 How Do I title: cell style m_textSize 12.0 with size flag 0 -> Revit prints 12.5 pt (schedule font); the title path calls cell_text_size
    import os
    src = open(os.path.join(os.path.dirname(__file__), "..", "rvtsheets", "schedule.py")).read()
    assert "cell_text_size(c00, sched_font)" in src
