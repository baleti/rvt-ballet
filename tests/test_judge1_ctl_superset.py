"""judge1 reuses a cached clean control whose readback ids cover the requested ones (same year, sample sha, guest script); never one of
another sample, year or guest script, and never one that lacks a requested id. Synthetic, no VM."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

def main():
    d = tempfile.mkdtemp()
    cf = os.path.join(d, 'abc.txt'); open(cf, 'w').write('RESULT ok\n')
    J.index_control(d, 2026, 'S' * 64, 'cs1', ['12', '5'], ['5|Mark'], cf)
    assert J.cached_control_superset(d, '2026', 'S' * 64, 'cs1', [], []) == cf            # no ids: any control of the sample
    assert J.cached_control_superset(d, 2026, 'S' * 64, 'cs1', ['5'], ['5|Mark']) == cf   # subset
    assert J.cached_control_superset(d, 2026, 'S' * 64, 'cs1', ['7'], []) is None          # id not covered
    assert J.cached_control_superset(d, 2026, 'S' * 64, 'cs1', [], ['5|Comments']) is None # param not covered
    assert J.cached_control_superset(d, 2025, 'S' * 64, 'cs1', [], []) is None             # other year
    assert J.cached_control_superset(d, 2026, 'T' * 64, 'cs1', [], []) is None             # other sample
    assert J.cached_control_superset(d, 2026, 'S' * 64, 'cs2', [], []) is None             # other guest script
    os.remove(cf); assert J.cached_control_superset(d, 2026, 'S' * 64, 'cs1', [], []) is None   # cache file gone
    print('judge1 control superset ok')

if __name__ == '__main__': main()
