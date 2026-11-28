"""c3x-opusjudge 218: an output byte-identical to its original while the case declares edits is a stale case (mutable in-place file restored
after the case was made: s207 p5_inplace_mix_2024 'FAIL readback 2/2' on a file hashing to the original); identity cases (no expectations) stay judged."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def test_stale_rule():
    assert J.stale_case([{'kind': 'param', 'eid': 1, 'name': 'Mark', 'type': 'String', 'value': 'x'}])
    assert J.stale_case([{'kind': 'move', 'eid': 1, 'd': [1, 0, 0]}])
    assert not J.stale_case([])

def test_wired_before_the_output_open():
    s = open(J.__file__).read(); i = s.index("if osha == c['osha'] and stale_case(c['exp'])")
    assert i < s.index("txt = guest_run(guest, c['year'], c['out'], loc, par", i)
