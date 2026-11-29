"""c4x-opusadds 2026-11-29: genlib.setphase (used by the floor ADD generator) blindly replaces id 7019 by 64113 in new records. The guard must
refuse when a template record references a NON-Phase element 7019 and allow absent ids or a real Phase 7019. Synthetic bytes only."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import rvt_layout_guard as LG
REF = b'\x00' * 5 + (7019).to_bytes(8, 'little') + b'\x01' * 3

def test_absent_id_allowed():
    assert LG.phase_swap_refusal([b'\x00' * 40, b'abc'], lambda i: 'Level') is None

def test_foreign_level_7019_refused():
    m = LG.phase_swap_refusal([b'xx', REF], lambda i: 'Level')
    assert m and m.startswith('REFUSED') and '7019' in m and 'Level' in m

def test_unknown_7019_refused():
    assert LG.phase_swap_refusal([REF], lambda i: None)

def test_real_phase_allowed():
    assert LG.phase_swap_refusal([REF], lambda i: 'Phase') is None

def test_four_byte_ids():
    assert LG.phase_swap_refusal([(7019).to_bytes(4, 'little')], lambda i: 'Level', W=4)
