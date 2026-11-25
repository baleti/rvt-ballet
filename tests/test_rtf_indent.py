from rvtsheets.gfx import rtf_indents, rtf_text, rtf_styled
from rvtsheets.svg import tspans

# shapes of the Snowdon cover sheet 'How to use this project' notes (synthetic text)
R = (rb'{\rtf1{\fonttbl{\f0 Arial;}}\pard Intro\par\pard\li1440 Model A\par Model B\par\pard {\pntext 1.\tab}{\*\pn\pnlvlbody}'
     rb'\fi-360\li720 Open\line more\par{\pntext 2.\tab}Two \endash  x\par\pard End\par}')


def test_indents_per_line_from_paragraph_state():
    assert rtf_text(R).split('\n') == ['Intro', 'Model A', 'Model B', '1.\tOpen', 'more', '2.\tTwo – x', 'End']
    assert rtf_indents(R) == [0, 1440, 1440, 720, 720, 720, 0]          # \li set after the item number still holds for it; \fi not applied


def test_fi_switch(monkeypatch):
    monkeypatch.setenv('RVT_RTF_FI', '1')
    assert rtf_indents(R)[3:6] == [360, 720, 360]


def test_no_indent_is_none_and_symbols():
    assert rtf_indents(rb'{\rtf1\pard a\par b\par}') is None
    assert rtf_styled(rb'{\rtf1\b Auto \endash  In\b0  x\par}') == [[('Auto – In', True, False), (' x', False, False)]]


def test_tspans_offsets_lines():
    s = tspans(['a', 'b'], 1.0, 2.0, 3.0, indents=[0.0, 25.4])
    assert 'x="1.000"' in s and 'x="26.400"' in s


def test_list_lines_and_list_tspans():
    from rvtsheets.gfx import rtf_list_lines
    assert rtf_list_lines(R) == [False, False, False, True, True, True, False]
    # number at the indent, item text one tab (6.35 mm = 1/4") after the number start, the item's continuation line under the item text
    s = tspans(['1.\tOpen', 'more', 'End'], 0.0, 2.0, 3.0, measure=lambda t: len(t) * 1.0, indents=[6.35, 6.35, 0.0], lists=[True, True, False], list_tab=6.35)
    assert '<tspan x="6.350">1.</tspan><tspan x="12.700">Open</tspan>' in s and 'x="12.700" dy="3.000">more' in s and 'x="0.000" dy="3.000">End' in s
