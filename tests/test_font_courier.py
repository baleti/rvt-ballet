from rvtsheets.svg import font_stack
from rvtsheets import viewdraw


def test_courier_new_falls_back_to_monospace_not_arial():
    st = font_stack('Courier New')
    assert st.startswith("'Courier New'") and 'monospace' in st and 'Arial' not in st
    assert viewdraw._SUBST['courier new'][0] == 'DejaVu Sans Mono'
