"""upbuild.frames_reproduce (c5x-opusupgrade 2026-11-30): the lab partition frame writer assumes 4-byte record ids. On an Autodesk
2024+ sample it must report that it does NOT reproduce the source frames with W=4 (so upbuild refuses) and that W=8 does; on 2022 W=4
is exact. Autodesk sample files only (RVT_CORPUS, default ~/rvt-research/corpus); skipped when absent."""
import os, sys, glob
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_upgrade_lab'); sys.path.insert(0, H)
CORP = os.environ.get('RVT_CORPUS', os.path.expanduser('~/rvt-research/corpus'))

def _part(pattern):
    fs = sorted(glob.glob(os.path.join(CORP, pattern)))
    if not fs: return None
    import upbuild, cfb, rvtw, wlpart, framegen
    S = cfb.CFB(open(fs[0], 'rb').read()).streams()
    n = max((k for k in S if k.startswith('Partitions/')), key=lambda k: len(S[k].data))
    pt = wlpart.Partition(rvtw.Stream(bytes(S[n].data)), 16)
    raws = [bytes(m['raw']) for m in pt.mem]
    return upbuild, pt, raws, framegen.sections([len(g) for g in pt.gaps], len(raws))

def test_2022_w4_exact():
    r = _part('2022/*rst_basic*.rvt')
    if r is None: print('SKIP no 2022 sample'); return
    up, pt, raws, secs = r
    assert up.frames_reproduce(pt, raws, secs)

def test_2024_w4_refused_w8_exact():
    r = _part('2024/*HVAC*.rvt')
    if r is None: print('SKIP no 2024 sample'); return
    up, pt, raws, secs = r
    assert not up.frames_reproduce(pt, raws, secs)          # upbuild.partition raises Refuse on this
    assert up.frames_reproduce(pt, raws, secs, W=8)

if __name__ == '__main__':
    test_2022_w4_exact(); print('2022 ok')
    test_2024_w4_refused_w8_exact(); print('2024 ok')
