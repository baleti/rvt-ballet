"""c3x-opusdiag 2026-11-28: lab switches of rvt_new_episode for the Revit 2026 multi-partition save (VM cases94 PASS, 2026 Electrical sample):
EP_RENAME_NEWEST=1 renames the newest of several partitions up by one (/41 -> /42) and EP_BUMP_F1_FROM=<old newest episode> re-points f1 of every
unchanged row on that episode to the new one (f0/f2 kept), as Revit's twin does. Default (no switches) is refused since queue 101 (VM cases103: partial sets are CorruptModel).
Local Autodesk sample; slow (RVT_SLOW=1)."""
import os, sys, struct, subprocess, tempfile, pytest
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'); sys.path[:0] = [T, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
S = os.path.expanduser('~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt')

def _rows(p):
    import adiff
    et = adiff.graw(p, 'Global/ElemTable'); n = struct.unpack_from('<I', et, 2)[0]
    return {struct.unpack_from('<Q', et, 6 + 40 * k)[0]: struct.unpack_from('<3I', et, 6 + 40 * k + 8) for k in range(n)}

def _parts(p):
    import cfb
    return sorted(n for n in cfb.CFB(open(p, 'rb').read()).streams() if n.startswith('Partitions/'))

@pytest.mark.skipif(not os.path.exists(S) or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
@pytest.mark.parametrize('switches', [False, True])
def test_rename_newest_and_f1(switches):
    o = os.path.join(tempfile.mkdtemp(), 'o.rvt'); e = dict(os.environ)
    if switches: e.update(EP_RENAME_NEWEST='1', EP_BUMP_F1_FROM='1260')
    r = subprocess.run([sys.executable, os.path.join(T, 'rvt_new_episode.py'), S, S, o], capture_output=True, text=True, env=e)
    if not switches:      # queue 101 (11-29): without the full rename-up set this layout is CorruptModel (VM cases103) -> refused, nothing written
        assert r.returncode != 0 and 'REFUSED' in r.stdout + r.stderr and not os.path.exists(o); return
    assert r.returncode == 0, r.stdout + r.stderr
    a, b = _rows(S), _rows(o); moved = [i for i in a if a[i][1] == 1260]
    if switches:
        assert 'Partitions/42' in _parts(o) and 'Partitions/41' not in _parts(o)
        assert all(b[i] == (a[i][0], 1261, a[i][2]) for i in moved) and len(moved) == 2704
        assert all(b[i] == a[i] for i in a if a[i][1] != 1260)
    else:
        assert _parts(o) == _parts(S) and all(b[i] == a[i] for i in a)
