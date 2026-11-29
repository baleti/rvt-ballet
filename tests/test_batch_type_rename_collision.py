"""c4x-opusyears 174: two type renames (SymbolInfo.m_name) onto the same new name in ONE save each pass the per-op duplicate check (it reads
the source, where the name is free), giving duplicate type names Revit forbids. _check_batch_names covered only Level/Grid/view names;
now type/family renames too. Synthetic, no model. Fails without the fix."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import edit
mk = lambda e, v: {'op': 'set_string', 'eid': e, 'field': 'SymbolInfo.m_name', 'value': v}


def test_two_types_same_new_name_refused():
    try: edit._check_batch_names([mk(10, 'Type X'), mk(11, 'type x ')]); raise AssertionError('accepted')
    except edit.EditError as e: assert 'same name' in str(e)


def test_distinct_names_and_same_element_pass():
    edit._check_batch_names([mk(10, 'Type X'), mk(11, 'Type Y'), mk(10, 'Type X')])
