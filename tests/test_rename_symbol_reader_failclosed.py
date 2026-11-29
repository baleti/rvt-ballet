"""c4x-opusyears 171: _check_symbol_name_unique let the rename through when the parameter reader raised (except Exception: return), so a
FamilySymbol rename onto a sibling's name was unchecked whenever the reader failed. Now refused. Synthetic (reader stubbed to raise);
fails without the fix. Measured: the reader exposes every FamilySymbol on the 2021/2024 Construction templates (144/144) and 2024 HVAC (197)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import edit, save


def test_reader_failure_refuses():
    old = save._read_params
    def boom(b): raise MemoryError('reader died')
    save._read_params = boom
    try:
        edit._check_symbol_name_unique(os.devnull, {'op': 'set_string', 'eid': 1, 'field': 'SymbolInfo.m_name', 'value': 'x'})
        raise AssertionError('rename accepted although the type names could not be read')
    except edit.EditError as e: assert 'cannot read the type names' in str(e)
    finally: save._read_params = old
