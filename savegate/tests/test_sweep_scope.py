"""50: sweeping orphan temps of 'a.dwg' must not delete the live temp of a DIFFERENT document ('a.dwg.bak', or one sharing a 40-char name prefix)."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate import atomic


def test_sweep_leaves_other_documents(tmp_path):
    long1 = 'x' * 45 + '.dwg'; long2 = 'x' * 45 + '.rvt'
    mine = atomic.write_temp(str(tmp_path / 'a.dwg'), b'1')
    other = atomic.write_temp(str(tmp_path / 'a.dwg.bak'), b'2')
    l1 = atomic.write_temp(str(tmp_path / long1), b'3'); l2 = atomic.write_temp(str(tmp_path / long2), b'4')
    assert atomic.sweep_own_temps(str(tmp_path / 'a.dwg')) == 1
    assert not os.path.exists(mine) and os.path.exists(other)
    assert atomic.sweep_own_temps(str(tmp_path / long1)) == 1
    assert not os.path.exists(l1) and os.path.exists(l2)
